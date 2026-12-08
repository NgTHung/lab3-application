# Vendored RAPTOR clustering

`cluster_utils.py`, `tree_structures.py` and `utils.py` are copied **unchanged** from the
official RAPTOR implementation (Sarthi et al., ICLR 2024), MIT license (see `LICENSE`):

- Repository: https://github.com/parthsarthi03/raptor
- Commit: `7da1d48a7e1d7dec61a63c9d9aae84e2dfaa5767` (2024-09-03), directory `raptor/`

Only `__init__.py` and this file are ours. The upstream `__init__.py` is not copied because it
imports the OpenAI-based QA and summarization models.

Keep these files byte-identical to upstream so the clustering can be cited as the reference
implementation. Adapt behaviour in `indexing/build_tree.py` (`cluster_layer`), not here. To check:

```bash
git clone https://github.com/parthsarthi03/raptor /tmp/raptor
git -C /tmp/raptor checkout 7da1d48a7e1d7dec61a63c9d9aae84e2dfaa5767
diff /tmp/raptor/raptor/cluster_utils.py backend/indexing/raptor/cluster_utils.py
```

Upstream behaviour worth knowing, kept as is:

- UMAP is created without `random_state`, so it runs in parallel and is not deterministic:
  two builds from the same chunks give different trees, even with NumPy's global seed fixed
  (tested on the 648 handbook leaves: 129 vs 128 clusters). Treat each built index as one
  sample. Its `index_version` identifies it; keep the index used for reported results.
- `umap-learn` 0.6 warns that a future release will change its default layout pipeline.
  `pyproject.toml` keeps it below 0.7 so the legacy pipeline that RAPTOR was written against
  stays in use.
- GMM uses `random_state=0` in `GMM_cluster` and 224 (`RANDOM_SEED`) when choosing K by BIC.
- The recursive re-clustering of clusters over 3,500 tokens does not pass `tokenizer`,
  `reduction_dimension` or `threshold` down, so it uses the defaults. `cluster_layer` calls it
  with those same defaults, so the result is the same.
- Importing `cluster_utils` calls `logging.basicConfig(level=INFO)`.

## Our deviation: small-cluster guard

Upstream re-clusters any cluster over 3,500 tokens. For a cluster of 2-4 nodes, UMAP gets
`n_neighbors = int(sqrt(N - 1)) < 2` and raises `n_neighbors must be greater than 1`, which
stops the build. `cluster_layer` in `indexing/build_tree.py` wraps
`RAPTOR_Clustering.perform_clustering` for the duration of the call: such a group is returned
as one cluster instead of being split. The vendored files stay unchanged. The number of
clusters kept whole this way is written to the index manifest as `clusters_kept_whole`
(0 in index `86b3bd444458`, built 2026-12-08).
