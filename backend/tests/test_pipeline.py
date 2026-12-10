import json
from types import SimpleNamespace

import numpy as np
import pytest

from app.config import Settings
from app.schemas import AskRequest, ChatTurn
from app.services.index_store import IndexStore, Node
from app.services.llm import CallStats, LLMClient, ThinkFilter, strip_thinking
from app.services.pipeline import EmptyAnswerError, NotReadyError, Pipeline, clean_rewrite
from app.services.prompts import TRUNCATION_NOTE
from app.services.request_log import Trace
from app.services.retrievers import collapsed_tree


def node(i, layer, tokens, pages=(1,)):
    return Node(
        node_id=f"n{i}", layer=layer, text=f"text {i}", pages=list(pages),
        pdf_pages=[p + 1 for p in pages], section="S", n_tokens=tokens,
    )


@pytest.fixture()
def store():
    nodes = [node(0, 0, 100), node(1, 0, 100), node(2, 1, 150), node(3, 0, 100)]
    embs = np.eye(4, dtype=np.float32)
    return IndexStore(nodes, embs, {"index_version": "test"})


@pytest.fixture()
def settings(tmp_path):
    return Settings(data_dir=tmp_path)


def log_records(settings):
    path = settings.data_dir / "requests.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_collapsed_tree_stops_at_first_overflow(store):
    q = np.array([0.1, 0.9, 0.8, 0.7], dtype=np.float32)  # order: n1, n2, n3, n0
    got = [n.node_id for n, _ in collapsed_tree(store, q, budget_tokens=300)]
    assert got == ["n1", "n2"]  # n3 would make 350 > 300 -> stop (no skipping ahead)


def test_flat_excludes_summaries(store):
    q = np.array([0.1, 0.9, 0.8, 0.7], dtype=np.float32)
    got = [n.node_id for n, _ in collapsed_tree(store, q, budget_tokens=1000, layers={0})]
    assert got == ["n1", "n3", "n0"]


class FakeEmbedder:
    def __init__(self):
        self.seen: list[str] = []

    def encode(self, texts):
        self.seen.extend(texts)
        return np.array([[0.1, 0.9, 0.8, 0.7]], dtype=np.float32)


class FakeLLM:
    """complete() returns `rewrite` for the condense prompt and `answer` for the reader prompt."""

    def __init__(self, answer, rewrite="câu hỏi độc lập", finish_reason="stop", fail_rewrite=False):
        self.answer = answer
        self.rewrite = rewrite
        self.finish_reason = finish_reason
        self.fail_rewrite = fail_rewrite
        self.calls: list[list[dict]] = []

    def _is_condense(self, messages):
        return "CÂU HỎI ĐỘC LẬP" in messages[-1]["content"]

    def complete(self, messages, max_tokens=None, stats=None):
        self.calls.append(messages)
        stats = stats or CallStats()
        if self._is_condense(messages):
            if self.fail_rewrite:
                raise RuntimeError("provider down")
            stats.finish_reason = "stop"
            return self.rewrite
        stats.finish_reason = self.finish_reason
        return self.answer

    def stream(self, messages, max_tokens=None, stats=None):
        self.calls.append(messages)
        if stats is not None:
            stats.finish_reason = self.finish_reason
        words = self.answer.split(" ") if self.answer else []
        for i, word in enumerate(words):
            yield word if i == 0 else " " + word


def test_pipeline_answer_maps_citations(store, settings):
    p = Pipeline(settings, store, FakeEmbedder(), FakeLLM("Câu trả lời [2]."))
    resp = p.answer(AskRequest(question="q", budget_tokens=300))
    assert [c.node_id for c in resp.citations] == ["n2"]
    assert resp.meta.index_version == "test" and not resp.refused
    assert not resp.meta.truncated and resp.meta.history_turns == 0 and resp.meta.retrieval_query is None


def test_pipeline_refusal(store, settings):
    p = Pipeline(settings, store, FakeEmbedder(), FakeLLM("Sổ tay không đề cập đến nội dung này."))
    resp = p.answer(AskRequest(question="q"))
    assert resp.refused and resp.citations == []


def test_pipeline_without_index(settings):
    p = Pipeline(settings, None, None, None)
    with pytest.raises(NotReadyError):
        p.validate(AskRequest(question="q"))
    assert p.health().status == "degraded"


HISTORY = [
    ChatTurn(question="Điều kiện hoãn thi?", answer="Ốm đau, tai nạn [1]."),
    ChatTurn(question="Nộp đơn ở đâu?", answer="Phòng đào tạo [2][3]."),
]


def test_history_rewrites_retrieval_query_and_reaches_reader(store, settings):
    embedder, llm = FakeEmbedder(), FakeLLM("Trong 05 ngày làm việc [1].", rewrite='"Hạn nộp đơn hoãn thi là bao lâu?"')
    p = Pipeline(settings, store, embedder, llm)
    resp = p.answer(AskRequest(question="Hạn nộp thì sao?", history=HISTORY))

    assert embedder.seen == ["Hạn nộp đơn hoãn thi là bao lâu?"]
    assert resp.meta.retrieval_query == "Hạn nộp đơn hoãn thi là bao lâu?"
    assert resp.meta.history_turns == 2
    reader = llm.calls[-1]
    assert [m["role"] for m in reader] == ["system", "user", "assistant", "user", "assistant", "user"]
    assert reader[2]["content"] == "Ốm đau, tai nạn."  # old [n] markers removed
    assert reader[4]["content"] == "Phòng đào tạo."
    assert "Hạn nộp thì sao?" in reader[-1]["content"] and "NGỮ CẢNH" in reader[-1]["content"]


def test_history_rewrite_failure_falls_back_to_previous_question(store, settings):
    embedder = FakeEmbedder()
    p = Pipeline(settings, store, embedder, FakeLLM("Đáp án [1].", fail_rewrite=True))
    resp = p.answer(AskRequest(question="Hạn nộp thì sao?", history=HISTORY))
    assert embedder.seen == ["Nộp đơn ở đâu?\nHạn nộp thì sao?"]
    assert log_records(settings)[-1]["condense_fallback"].startswith("RuntimeError")
    assert resp.answer == "Đáp án [1]."


def test_history_without_llm_rewrite(store, tmp_path):
    settings = Settings(data_dir=tmp_path, condense_with_llm=False)
    embedder, llm = FakeEmbedder(), FakeLLM("Đáp án [1].")
    Pipeline(settings, store, embedder, llm).answer(AskRequest(question="Còn gì nữa?", history=HISTORY))
    assert embedder.seen == ["Nộp đơn ở đâu?\nCòn gì nữa?"]
    assert len(llm.calls) == 1  # reader only


def test_select_history_limits_turns_and_tokens(store, tmp_path):
    turns = [ChatTurn(question=f"q{i}", answer="a " * 50) for i in range(6)]
    p = Pipeline(Settings(data_dir=tmp_path, history_max_turns=4, history_max_tokens=10_000), store, None, None)
    assert [t.question for t in p.select_history(turns)] == ["q2", "q3", "q4", "q5"]
    p = Pipeline(Settings(data_dir=tmp_path, history_max_turns=4, history_max_tokens=150), store, None, None)
    kept = p.select_history(turns)
    assert kept and kept[-1].question == "q5" and len(kept) < 4
    p = Pipeline(Settings(data_dir=tmp_path, history_max_turns=0), store, None, None)
    assert p.select_history(turns) == []


def test_clean_rewrite():
    assert clean_rewrite('\n"Hạn nộp đơn là bao lâu?"\nGiải thích...') == "Hạn nộp đơn là bao lâu?"
    assert clean_rewrite("CÂU HỎI ĐỘC LẬP: Học phí là bao nhiêu?") == "Học phí là bao nhiêu?"
    assert clean_rewrite("  \n ") == ""


def test_truncated_answer_is_flagged(store, settings):
    p = Pipeline(settings, store, FakeEmbedder(), FakeLLM("Sinh viên phải nộp đơn [1] trong", finish_reason="length"))
    resp = p.answer(AskRequest(question="q"))
    assert resp.meta.truncated
    assert resp.answer.endswith(TRUNCATION_NOTE)
    assert log_records(settings)[-1]["truncated"] is True


def test_truncated_stream_sends_note(store, settings):
    p = Pipeline(settings, store, FakeEmbedder(), FakeLLM("Sinh viên phải nộp", finish_reason="length"))
    events = list(p.stream(AskRequest(question="q")))
    tokens = "".join(d["t"] for e, d in events if e == "token")
    done = events[-1][1]
    assert events[-1][0] == "done" and done["meta"]["truncated"]
    assert tokens == done["answer"] and tokens.endswith(TRUNCATION_NOTE)


def test_empty_answer_after_thinking_is_an_error(store, settings):
    p = Pipeline(settings, store, FakeEmbedder(), FakeLLM("", finish_reason="length"))
    with pytest.raises(EmptyAnswerError, match="reasoning"):
        p.answer(AskRequest(question="q"))
    with pytest.raises(EmptyAnswerError):
        list(p.stream(AskRequest(question="q")))
    records = log_records(settings)
    assert [r["status"] for r in records] == ["error", "error"]
    assert "EmptyAnswerError" in records[-1]["error"]


def test_request_log_records_timings(store, settings):
    p = Pipeline(settings, store, FakeEmbedder(), FakeLLM("Đáp án [1]."))
    resp = p.answer(AskRequest(question="Điều kiện hoãn thi?", history=HISTORY))
    rec = log_records(settings)[-1]
    assert rec["request_id"] == resp.meta.request_id
    assert rec["status"] == "ok" and rec["endpoint"] == "ask"
    assert rec["question"] == "Điều kiện hoãn thi?" and rec["history_in"] == 2 and rec["history_used"] == 2
    assert {"condense_ms", "embed_ms", "retrieve_ms"} <= rec["steps_ms"].keys()
    assert rec["llm_answer"]["finish_reason"] == "stop" and "queue_ms" in rec["llm_answer"]
    assert "llm_condense" in rec and rec["total_ms"] >= 0 and rec["prompt_tokens_est"] > 0


def test_processing_time_excludes_both_llm_slot_waits(store, settings, monkeypatch):
    class QueuedLLM(FakeLLM):
        def complete(self, messages, max_tokens=None, stats=None):
            stats.queue_ms = 600 if self._is_condense(messages) else 1600
            return super().complete(messages, max_tokens=max_tokens, stats=stats)

    monkeypatch.setattr(Trace, "elapsed_ms", lambda self: 3000)
    pipeline = Pipeline(settings, store, FakeEmbedder(), QueuedLLM("Đáp án [1]."))
    response = pipeline.answer(AskRequest(question="Hạn nộp thì sao?", history=HISTORY))
    assert response.meta.latency_ms == 3000
    assert response.meta.processing_ms == 800


def test_request_log_marks_cancelled_stream(store, settings):
    p = Pipeline(settings, store, FakeEmbedder(), FakeLLM("một hai ba bốn"))
    gen = p.stream(AskRequest(question="q"))
    next(gen), next(gen)  # retrieved + first token, then the client goes away
    gen.close()
    assert log_records(settings)[-1]["status"] == "cancelled"


def test_request_log_can_be_disabled(store, tmp_path):
    settings = Settings(data_dir=tmp_path, request_log=False)
    Pipeline(settings, store, FakeEmbedder(), FakeLLM("Đáp án [1].")).answer(AskRequest(question="q"))
    assert not (tmp_path / "requests.jsonl").exists()


def test_strip_thinking():
    assert strip_thinking("<think>hmm</think>\nĐáp án") == "Đáp án"
    assert strip_thinking("reasoning...</think>Đáp án") == "Đáp án"
    assert strip_thinking("<think>still reasoning when the limit hit") == ""


def test_think_filter_across_chunks():
    f = ThinkFilter()
    chunks = ["Xin <th", "ink>secret", " stuff</thi", "nk> chào", " bạn"]
    out = "".join(f.feed(c) for c in chunks) + f.flush()
    assert out == "Xin chào bạn"
    assert f.dropped == len("secret stuff")


# --- LLMClient against a fake OpenAI client -------------------------------------------

def chunk(content=None, finish=None, reasoning=None):
    delta = SimpleNamespace(content=content, reasoning_content=reasoning)
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=finish)], usage=None)


class FakeStream:
    def __init__(self, chunks):
        self.chunks = chunks
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True

    def __iter__(self):
        return iter(self.chunks)


def fake_client(llm: LLMClient, result):
    llm.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: result)))


def test_llm_stream_stats_on_truncation():
    llm = LLMClient(Settings())
    fake_client(llm, FakeStream([chunk(reasoning="nghĩ..."), chunk("<think>a"), chunk("b</think>Đáp"), chunk(" án", "length")]))
    stats = CallStats()
    assert "".join(llm.stream([], stats=stats)) == "Đáp án"
    assert stats.truncated and stats.first_chunk_ms is not None and stats.first_token_ms is not None
    assert stats.thinking_chars == len("nghĩ...") + len("ab") and stats.answer_chars == len("Đáp án")
    assert not stats.ended_in_thinking


def test_llm_stream_ending_inside_thinking():
    llm = LLMClient(Settings())
    fake_client(llm, FakeStream([chunk("<think>still"), chunk(" going", "length")]))
    stats = CallStats()
    assert list(llm.stream([], stats=stats)) == []
    assert stats.ended_in_thinking and stats.truncated and stats.first_token_ms is None


def test_llm_complete_stats():
    llm = LLMClient(Settings())
    message = SimpleNamespace(content="<think>dài quá", reasoning_content=None)
    resp = SimpleNamespace(
        choices=[SimpleNamespace(message=message, finish_reason="length")],
        usage=SimpleNamespace(completion_tokens=2048),
    )
    fake_client(llm, resp)
    stats = CallStats()
    assert llm.complete([], stats=stats) == ""
    assert stats.truncated and stats.ended_in_thinking and stats.completion_tokens == 2048


def test_reasoning_effort_is_sent_only_when_set():
    assert LLMClient(Settings(llm_reasoning_effort="high"))._kwargs(None)["reasoning_effort"] == "high"
    assert "reasoning_effort" not in LLMClient(Settings(llm_reasoning_effort=""))._kwargs(None)


def test_brief_thinking_rule_reaches_reader_prompt(store, tmp_path):
    llm = FakeLLM("Đáp án [1].")
    Pipeline(Settings(data_dir=tmp_path, brief_thinking=True), store, FakeEmbedder(), llm).answer(AskRequest(question="q"))
    assert "think briefly" in llm.calls[-1][0]["content"]
    llm = FakeLLM("Đáp án [1].")
    Pipeline(Settings(data_dir=tmp_path), store, FakeEmbedder(), llm).answer(AskRequest(question="q"))
    assert "think briefly" not in llm.calls[-1][0]["content"]
