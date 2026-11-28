import numpy as np

from app.services.index_store import IndexStore, Node


def collapsed_tree(
    store: IndexStore,
    query_vec: np.ndarray,
    budget_tokens: int,
    layers: set[int] | None = None,
) -> list[tuple[Node, float]]:
    """Collapsed-tree retrieval (RAPTOR Algorithm 2).

    Ranks every node (optionally restricted to `layers`) by cosine similarity
    and takes nodes from the top until the token budget would overflow.
    Like the paper, selection stops at the first node that does not fit
    instead of skipping it and looking for shorter nodes further down.
    """
    scores = store.embeddings @ query_vec
    order = np.argsort(-scores)
    if layers is not None:
        allowed = np.isin(store.layers, list(layers))
        order = order[allowed[order]]

    selected: list[tuple[Node, float]] = []
    total = 0
    for i in order:
        total += int(store.n_tokens[i])
        if total > budget_tokens:
            break
        selected.append((store.nodes[i], float(scores[i])))
    return selected


def retrieve(
    mode: str, store: IndexStore, query_vec: np.ndarray, budget_tokens: int
) -> list[tuple[Node, float]]:
    if mode == "raptor":
        return collapsed_tree(store, query_vec, budget_tokens)
    if mode == "flat":
        # Same leaves, no summaries: the cleanest baseline against RAPTOR.
        return collapsed_tree(store, query_vec, budget_tokens, layers={0})
    raise NotImplementedError(f"Retrieval mode '{mode}' is not implemented yet")


SUPPORTED_MODES = {"raptor", "flat"}
