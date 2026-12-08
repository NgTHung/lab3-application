import numpy as np

from app.services.index_store import IndexStore, Node

# Reciprocal Rank Fusion constant (Cormack et al., 2009). Larger k flattens the
# advantage of the very top ranks; 60 is the value from the original paper.
RRF_K = 60

# Modes that need the question embedding. bm25 skips the encoder entirely.
DENSE_MODES = {"raptor", "flat", "hybrid"}
SUPPORTED_MODES = {"raptor", "flat", "bm25", "hybrid"}


def fill_budget(
    store: IndexStore, order: np.ndarray, scores: np.ndarray, budget_tokens: int
) -> list[tuple[Node, float]]:
    """Take nodes in `order` until the token budget would overflow.

    Like the RAPTOR paper, selection stops at the first node that does not fit
    instead of skipping it and looking for shorter nodes further down.
    """
    selected: list[tuple[Node, float]] = []
    total = 0
    for i in order:
        total += int(store.n_tokens[i])
        if total > budget_tokens:
            break
        selected.append((store.nodes[i], float(scores[i])))
    return selected


def collapsed_tree(
    store: IndexStore,
    query_vec: np.ndarray,
    budget_tokens: int,
    layers: set[int] | None = None,
) -> list[tuple[Node, float]]:
    """Collapsed-tree retrieval (RAPTOR Algorithm 2).

    Ranks every node (optionally restricted to `layers`) by cosine similarity
    and fills the token budget from the top.
    """
    scores = store.embeddings @ query_vec
    order = np.argsort(-scores, kind="stable")
    if layers is not None:
        allowed = np.isin(store.layers, list(layers))
        order = order[allowed[order]]
    return fill_budget(store, order, scores, budget_tokens)


def bm25_order(store: IndexStore, query: str) -> tuple[np.ndarray, np.ndarray]:
    """Nodes that share at least one term with the query, best BM25 score first."""
    scores = store.bm25.scores(query)
    order = np.argsort(-scores, kind="stable")
    return order[scores[order] > 0], scores


def bm25_tree(store: IndexStore, query: str, budget_tokens: int) -> list[tuple[Node, float]]:
    """Collapsed-tree retrieval with BM25 in place of cosine similarity.

    Corresponds to the paper's "BM25 + RAPTOR" setting. Nodes with no query
    term in common score 0 and are never selected, so a query with no lexical
    match retrieves nothing and the reader refuses.
    """
    order, scores = bm25_order(store, query)
    return fill_budget(store, order, scores, budget_tokens)


def hybrid_tree(
    store: IndexStore, query: str, query_vec: np.ndarray, budget_tokens: int
) -> list[tuple[Node, float]]:
    """Dense and BM25 rankings over the whole tree, merged by Reciprocal Rank Fusion.

    score(v) = 1 / (RRF_K + dense rank) + 1 / (RRF_K + BM25 rank), ranks 1-based.
    A node with no BM25 match gets only the dense term. RRF uses ranks rather
    than raw scores, so cosine similarities and BM25 scores, which live on
    different scales, need no normalization.
    """
    n = len(store.nodes)
    fused = np.zeros(n, dtype=np.float64)

    dense_order = np.argsort(-(store.embeddings @ query_vec), kind="stable")
    fused[dense_order] += 1.0 / (RRF_K + np.arange(1, n + 1))

    lexical_order, _ = bm25_order(store, query)
    fused[lexical_order] += 1.0 / (RRF_K + np.arange(1, len(lexical_order) + 1))

    order = np.argsort(-fused, kind="stable")
    return fill_budget(store, order, fused, budget_tokens)


def retrieve(
    mode: str,
    store: IndexStore,
    query_vec: np.ndarray | None,
    budget_tokens: int,
    query: str = "",
) -> list[tuple[Node, float]]:
    if mode == "raptor":
        return collapsed_tree(store, query_vec, budget_tokens)
    if mode == "flat":
        # Same leaves, no summaries: the cleanest baseline against RAPTOR.
        return collapsed_tree(store, query_vec, budget_tokens, layers={0})
    if mode == "bm25":
        return bm25_tree(store, query, budget_tokens)
    if mode == "hybrid":
        return hybrid_tree(store, query, query_vec, budget_tokens)
    raise NotImplementedError(f"Retrieval mode '{mode}' is not implemented yet")
