import numpy as np
import pytest

pytestmark = pytest.mark.slow  # UMAP + numba JIT: ~45 s. Run with: uv run pytest -m slow

pytest.importorskip("umap")
pytest.importorskip("sklearn")

from indexing.build_tree import cluster_layer  # noqa: E402


def test_cluster_layer_returns_index_clusters_covering_every_row():
    rng = np.random.default_rng(0)
    centers = rng.normal(size=(3, 32)) * 5
    embs = np.vstack([c + rng.normal(scale=0.1, size=(15, 32)) for c in centers]).astype(np.float32)
    texts = [f"đoạn {i}" for i in range(len(embs))]

    clusters = cluster_layer(embs, texts)

    assert clusters and all(clusters)
    assert {i for c in clusters for i in c} == set(range(len(embs)))
    assert all(isinstance(i, int) for c in clusters for i in c)
    # rows from different blobs never share a cluster
    for c in clusters:
        assert len({i // 15 for i in c}) == 1


def test_cluster_layer_splits_clusters_over_the_token_limit():
    rng = np.random.default_rng(1)
    embs = (rng.normal(size=(1, 32)) + rng.normal(scale=0.01, size=(30, 32))).astype(np.float32)
    texts = ["chữ " * 400] * 30  # ~12k tokens in one tight blob, limit is 3,500
    clusters = cluster_layer(embs, texts)
    assert len(clusters) > 1
