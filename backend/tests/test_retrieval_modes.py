import numpy as np
import pytest

from app.config import Settings
from app.schemas import AskRequest
from app.services.bm25 import BM25, tokenize
from app.services.index_store import IndexStore, Node
from app.services.pipeline import Pipeline
from app.services.retrievers import RRF_K, bm25_order, bm25_tree, hybrid_tree, retrieve

TEXTS = [
    "Điều 12. Sinh viên được hoãn thi khi ốm đau hoặc tai nạn.",
    "Học phí được nộp theo từng học kỳ tại phòng kế hoạch tài chính.",
    "Tóm tắt: hoãn thi, học phí và các thủ tục hành chính.",
    "Sinh viên đăng ký học phần trên cổng thông tin đào tạo.",
]


def make_store():
    nodes = [
        Node(node_id=f"n{i}", layer=1 if i == 2 else 0, text=t, pages=[i + 1], pdf_pages=[i + 2],
             section="S", n_tokens=100)
        for i, t in enumerate(TEXTS)
    ]
    return IndexStore(nodes, np.eye(4, dtype=np.float32), {"index_version": "test"})


@pytest.fixture()
def store():
    return make_store()


def test_tokenize_lowercases_and_adds_syllable_pairs():
    assert tokenize("Học Phí, hoãn") == ["học", "phí", "hoãn", "học phí", "phí hoãn"]


def test_tokenize_normalizes_unicode():
    decomposed = "ho\u0061\u0306\u0303n"  # "hoẵn" written with combining marks
    assert tokenize(decomposed) == tokenize("hoẵn")


def test_bm25_prefers_phrase_match_and_rare_terms():
    bm = BM25(TEXTS)
    s = bm.scores("học phí")
    assert s.argmax() == 1  # the only chunk with the phrase, and the shortest of the two
    assert s[3] > 0 and s[3] < s[1]  # "học" alone (in "học phần") still counts, less
    assert s[0] == 0
    assert bm.idf("điều") > bm.idf("sinh")  # rarer term weighs more


def test_bm25_no_match_scores_zero():
    assert not BM25(TEXTS).scores("xyz").any()


def test_bm25_tree_searches_summaries_and_skips_non_matches(store):
    got = [n.node_id for n, _ in bm25_tree(store, "hoãn thi", budget_tokens=10_000)]
    assert set(got) == {"n0", "n2"}  # leaf and summary; n1, n3 share no term
    assert bm25_tree(store, "xyz", budget_tokens=10_000) == []


def test_bm25_tree_respects_budget(store):
    assert len(bm25_tree(store, "hoãn thi", budget_tokens=150)) == 1


def test_hybrid_fuses_ranks(store):
    q = np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float32)  # dense order: n3, n0, n1, n2 (stable ties)
    lexical, _ = bm25_order(store, "học phí")
    lex_rank = {int(i): r for r, i in enumerate(lexical, start=1)}
    assert 0 not in lex_rank and 3 in lex_rank  # n0 shares no term; n3 has "học"
    dense_rank = {3: 1, 0: 2, 1: 3, 2: 4}
    expected = {
        f"n{i}": 1 / (RRF_K + dense_rank[i]) + (1 / (RRF_K + lex_rank[i]) if i in lex_rank else 0)
        for i in range(4)
    }
    hits = hybrid_tree(store, "học phí", q, budget_tokens=10_000)
    assert {n.node_id: s for n, s in hits} == pytest.approx(expected)
    assert [n.node_id for n, _ in hits] == sorted(expected, key=lambda k: -expected[k])
    assert hits[-1][0].node_id == "n0"  # dense rank 2, but no lexical match: fused last


def test_hybrid_keeps_dense_hits_without_lexical_match(store):
    q = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
    ids = [n.node_id for n, _ in hybrid_tree(store, "xyz", q, budget_tokens=10_000)]
    assert ids[0] == "n0" and len(ids) == 4


def test_retrieve_dispatches_all_modes(store):
    q = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
    for mode in ("raptor", "flat", "bm25", "hybrid"):
        assert retrieve(mode, store, q, 10_000, query="hoãn thi")


class CountingEmbedder:
    def __init__(self):
        self.calls = 0

    def encode(self, texts):
        self.calls += 1
        return np.array([[1.0, 0.0, 0.0, 0.0]], dtype=np.float32)


class EchoLLM:
    def complete(self, messages, max_tokens=None, stats=None):
        if stats is not None:
            stats.finish_reason = "stop"
        return "Đáp án [1]."


def test_pipeline_bm25_skips_embedder(store, tmp_path):
    emb = CountingEmbedder()
    p = Pipeline(Settings(data_dir=tmp_path), store, emb, EchoLLM())
    resp = p.answer(AskRequest(question="hoãn thi", mode="bm25"))
    assert emb.calls == 0
    assert resp.meta.mode == "bm25" and {r.node_id for r in resp.retrieved} == {"n0", "n2"}


def test_pipeline_hybrid_embeds_once(store, tmp_path):
    emb = CountingEmbedder()
    p = Pipeline(Settings(data_dir=tmp_path), store, emb, EchoLLM())
    p.validate(AskRequest(question="q", mode="hybrid"))  # no 501 any more
    resp = p.answer(AskRequest(question="học phí", mode="hybrid"))
    assert emb.calls == 1 and resp.meta.mode == "hybrid"
