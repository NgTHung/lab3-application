"""Step 3: chunks.jsonl -> index/ (nodes.jsonl, embeddings.npy, manifest.json)

  --flat-only   embed the leaves only (layer 0). Enough to run the app and the
                `flat` baseline end to end before RAPTOR clustering is plugged in.
  (default)     build RAPTOR layers on top: cluster -> summarize -> embed -> repeat.

Usage (from backend/):  uv run python -m indexing.build_tree --flat-only
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from app.config import get_settings
from app.services.embedder import Embedder
from app.services.index_store import Node, write_index
from app.services.prompts import summary_messages
from app.services.tokens import count_tokens

STOP_LAYER_SIZE = 11  # RAPTOR code: stop when a layer has <= reduction_dim + 1 nodes
MAX_LAYERS = 5


def cluster_layer(embeddings: np.ndarray, texts: list[str]) -> list[list[int]]:
    """Soft clusters of one layer: lists of row indices; a row may be in several clusters.

    Runs the official RAPTOR clustering (indexing/raptor, vendored unchanged) with its
    default settings: global UMAP (n_neighbors = int(sqrt(N - 1)), 10 dims) + GMM with
    K chosen by BIC, then local UMAP (n_neighbors = 10) + GMM inside each global
    cluster, membership threshold 0.1, and re-clustering of any cluster whose text
    exceeds 3,500 cl100k_base tokens.
    """
    from indexing.raptor.cluster_utils import RAPTOR_Clustering
    from indexing.raptor.tree_structures import Node as RaptorNode

    key = "emb"
    nodes = [RaptorNode(text, i, set(), {key: emb}) for i, (text, emb) in enumerate(zip(texts, embeddings))]
    clusters = RAPTOR_Clustering.perform_clustering(nodes, key)
    return [[n.index for n in cluster] for cluster in clusters]


def make_parent(node_id: str, layer: int, children: list[Node], summary: str) -> Node:
    pages = sorted({p for c in children for p in c.pages})
    pdf_pages = sorted({p for c in children for p in c.pdf_pages})
    sections = list(dict.fromkeys(c.section.split(" > ")[0] for c in children))
    section = sections[0] if len(sections) == 1 else " | ".join(sections[:3])
    return Node(
        node_id=node_id,
        layer=layer,
        text=summary,
        pages=pages,
        pdf_pages=pdf_pages,
        section=section,
        n_tokens=count_tokens(summary),
        children=[c.node_id for c in children],
    )


def build_raptor_layers(leaves, leaf_embs, embedder, settings):
    from app.services.llm import LLMClient

    llm = LLMClient(settings)
    all_nodes, all_embs = list(leaves), [leaf_embs]
    layer_nodes, layer_embs, layer = leaves, leaf_embs, 0

    while len(layer_nodes) > STOP_LAYER_SIZE and layer < MAX_LAYERS:
        clusters = cluster_layer(layer_embs, [n.text for n in layer_nodes])
        if len(clusters) <= 1:
            break
        groups = [[layer_nodes[i] for i in idx] for idx in clusters]
        print(f"layer {layer + 1}: summarizing {len(groups)} clusters")
        with ThreadPoolExecutor(max_workers=max(1, settings.llm_concurrency)) as pool:
            summaries = list(
                pool.map(lambda g: llm.complete(summary_messages([c.text for c in g]), 500), groups)
            )
        layer += 1
        parents = [
            make_parent(f"L{layer}-{k:04d}", layer, g, s) for k, (g, s) in enumerate(zip(groups, summaries))
        ]
        parent_embs = embedder.encode([p.text for p in parents])
        all_nodes += parents
        all_embs.append(parent_embs)
        layer_nodes, layer_embs = parents, parent_embs

    return all_nodes, np.vstack(all_embs)


def main() -> None:
    settings = get_settings()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--chunks", default=str(settings.data_dir / "processed" / "chunks.jsonl"))
    ap.add_argument("--out", default=str(settings.index_dir))
    ap.add_argument("--flat-only", action="store_true")
    args = ap.parse_args()

    with open(args.chunks, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f if line.strip()]
    leaves = [
        Node(
            node_id=f"L0-{i:04d}",
            layer=0,
            text=c["text"],
            pages=c["pages"],
            pdf_pages=c["pdf_pages"],
            section=c["path"],
            n_tokens=c["n_tokens"],
        )
        for i, c in enumerate(chunks)
    ]
    embedder = Embedder(settings.embed_model, settings.embed_device)
    print(f"embedding {len(leaves)} leaves with {settings.embed_model}")
    leaf_embs = embedder.encode([n.text for n in leaves])

    if args.flat_only:
        nodes, embs = leaves, leaf_embs
    else:
        nodes, embs = build_raptor_layers(leaves, leaf_embs, embedder, settings)

    from pathlib import Path

    version = write_index(
        Path(args.out),
        nodes,
        embs,
        embed_model=settings.embed_model,
        summarizer_model=None if args.flat_only else settings.model_label,
        flat_only=args.flat_only,
        clustering=None if args.flat_only else "RAPTOR cluster_utils @ 7da1d48",
        source_chunks=args.chunks,
    )
    print(f"index {version}: {len(nodes)} nodes -> {args.out}")


if __name__ == "__main__":
    main()
