import numpy as np
import pytest

from app.config import Settings
from app.schemas import AskRequest
from app.services.index_store import IndexStore, Node
from app.services.llm import ThinkFilter, strip_thinking
from app.services.pipeline import NotReadyError, Pipeline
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


def test_collapsed_tree_stops_at_first_overflow(store):
    q = np.array([0.1, 0.9, 0.8, 0.7], dtype=np.float32)  # order: n1, n2, n3, n0
    got = [n.node_id for n, _ in collapsed_tree(store, q, budget_tokens=300)]
    assert got == ["n1", "n2"]  # n3 would make 350 > 300 -> stop (no skipping ahead)


def test_flat_excludes_summaries(store):
    q = np.array([0.1, 0.9, 0.8, 0.7], dtype=np.float32)
    got = [n.node_id for n, _ in collapsed_tree(store, q, budget_tokens=1000, layers={0})]
    assert got == ["n1", "n3", "n0"]


class FakeEmbedder:
    def encode(self, texts):
        return np.array([[0.1, 0.9, 0.8, 0.7]], dtype=np.float32)


class FakeLLM:
    def __init__(self, answer):
        self.answer = answer

    def complete(self, messages, max_tokens=None):
        return self.answer

    def stream(self, messages, max_tokens=None):
        yield from self.answer.split(" ")


def test_pipeline_answer_maps_citations(store):
    p = Pipeline(Settings(), store, FakeEmbedder(), FakeLLM("Câu trả lời [2]."))
    resp = p.answer(AskRequest(question="q", budget_tokens=300))
    assert [c.node_id for c in resp.citations] == ["n2"]
    assert resp.meta.index_version == "test" and not resp.refused


def test_pipeline_refusal(store):
    p = Pipeline(Settings(), store, FakeEmbedder(), FakeLLM("Sổ tay không đề cập đến nội dung này."))
    resp = p.answer(AskRequest(question="q"))
    assert resp.refused and resp.citations == []


def test_pipeline_without_index():
    p = Pipeline(Settings(), None, None, None)
    with pytest.raises(NotReadyError):
        p.validate(AskRequest(question="q"))
    assert p.health().status == "degraded"


def test_strip_thinking():
    assert strip_thinking("<think>hmm</think>\nĐáp án") == "Đáp án"
    assert strip_thinking("reasoning...</think>Đáp án") == "Đáp án"


def test_think_filter_across_chunks():
    f = ThinkFilter()
    chunks = ["Xin <th", "ink>secret", " stuff</thi", "nk> chào", " bạn"]
    out = "".join(f.feed(c) for c in chunks) + f.flush()
    assert out == "Xin chào bạn"
