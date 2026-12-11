"""Step 3: chunks.jsonl -> index/ (nodes.jsonl, embeddings.npy, manifest.json)

  --flat-only   embed the leaves only (layer 0). Enough to run the app and the
                `flat` baseline end to end before RAPTOR clustering is plugged in.
  (default)     build RAPTOR layers on top: cluster -> summarize -> embed -> repeat.

Usage (from backend/):  uv run python -m indexing.build_tree --flat-only
"""

import argparse
import json
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from app.config import get_settings
from app.services.embedder import Embedder
from app.services.index_store import IndexStore, Node, write_index
from app.services.prompts import summary_messages
from app.services.tokens import count_tokens

STOP_LAYER_SIZE = 11  # RAPTOR code: stop when a layer has <= reduction_dim + 1 nodes
MAX_LAYERS = 5
CHECKPOINT_DIR = "_checkpoint"  # inside --out; holds every finished layer, used by --resume


def too_small_for_umap(n_nodes: int) -> bool:
    """RAPTOR's global UMAP uses n_neighbors = int(sqrt(N - 1)), which UMAP rejects below 2."""
    return int((n_nodes - 1) ** 0.5) < 2


def cluster_layer(embeddings: np.ndarray, texts: list[str], report: dict | None = None) -> list[list[int]]:
    """Soft clusters of one layer: lists of row indices; a row may be in several clusters.

    Runs the official RAPTOR clustering (indexing/raptor, vendored unchanged) with its
    default settings: global UMAP (n_neighbors = int(sqrt(N - 1)), 10 dims) + GMM with
    K chosen by BIC, then local UMAP (n_neighbors = 10) + GMM inside each global
    cluster, membership threshold 0.1, and re-clustering of any cluster whose text
    exceeds 3,500 cl100k_base tokens.

    One deviation, only where the upstream code would crash: when a cluster of 2-4
    nodes is over 3,500 tokens, RAPTOR re-clusters it and UMAP fails
    (n_neighbors = int(sqrt(N - 1)) = 1). Such a cluster is kept whole and summarized
    as one group instead. The 3,500 limit protected gpt-3.5's 4k context; the
    summarizer used here has a much larger one. `report["kept_whole"]` counts them.
    The vendored files stay unchanged: the guard wraps the class attribute that the
    upstream recursion calls, for the duration of this call only.
    """
    from indexing.raptor.cluster_utils import RAPTOR_Clustering
    from indexing.raptor.tree_structures import Node as RaptorNode

    upstream = RAPTOR_Clustering.perform_clustering
    kept_whole = 0

    def guarded(nodes, *args, **kwargs):
        nonlocal kept_whole
        if too_small_for_umap(len(nodes)):
            kept_whole += 1
            return [nodes]
        return upstream(nodes, *args, **kwargs)

    key = "emb"
    nodes = [RaptorNode(text, i, set(), {key: emb}) for i, (text, emb) in enumerate(zip(texts, embeddings))]
    RAPTOR_Clustering.perform_clustering = guarded
    try:
        clusters = RAPTOR_Clustering.perform_clustering(nodes, key)
    finally:
        RAPTOR_Clustering.perform_clustering = upstream
    if report is not None:
        report["kept_whole"] = report.get("kept_whole", 0) + kept_whole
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


SUMMARY_ATTEMPTS = 4


def summarize_groups(llm, groups, todo, pending, pending_path: Path, settings) -> int:
    """Summarize groups[k] for k in todo into pending["summaries"], saving after each one.

    A call is retried when it raises (provider 5xx, malformed response) or returns an
    empty summary. Returns how many summaries hit the token limit.
    """
    from app.services.llm import CallStats

    lock = threading.Lock()
    cut = 0

    def one(k: int) -> None:
        nonlocal cut
        messages = summary_messages([c.text for c in groups[k]])
        for attempt in range(1, SUMMARY_ATTEMPTS + 1):
            stats = CallStats()
            try:
                text = llm.complete(messages, stats=stats).strip()
                if not text:
                    raise RuntimeError("empty summary")
                break
            except Exception as exc:
                if attempt == SUMMARY_ATTEMPTS:
                    raise RuntimeError(f"cluster {k}: {SUMMARY_ATTEMPTS} attempts failed: {exc!r}") from exc
                print(f"cluster {k}: attempt {attempt} failed ({exc!r}), retrying")
                time.sleep(2 * attempt)
        with lock:
            pending["summaries"][str(k)] = text
            cut += stats.truncated
            pending_path.write_text(json.dumps(pending, ensure_ascii=False), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=max(1, settings.llm_concurrency)) as pool:
        for future in [pool.submit(one, k) for k in todo]:
            future.result()  # re-raise; finished summaries are already saved
    return cut


def build_raptor_layers(all_nodes, all_embs, embedder, settings, checkpoint: Path, report: dict):
    """Add summary layers on top of the highest layer in all_nodes (leaves, or a resumed checkpoint).

    Every finished layer is written to `checkpoint`. Inside a layer, the clustering and
    each summary are saved to `layer<N>_pending.json` as they finish, so --resume reuses
    them instead of paying for them again.
    """
    from app.services.llm import LLMClient

    llm = LLMClient(settings)
    all_nodes, all_embs = list(all_nodes), [all_embs]
    layer = max(n.layer for n in all_nodes)
    top = [i for i, n in enumerate(all_nodes) if n.layer == layer]
    layer_nodes, layer_embs = [all_nodes[i] for i in top], all_embs[0][top]
    if not (checkpoint / "manifest.json").exists():  # so --resume works even if layer 1 fails
        write_index(checkpoint, all_nodes, all_embs[0], partial=True, layers_done=layer)

    while len(layer_nodes) > STOP_LAYER_SIZE and layer < MAX_LAYERS:
        pending_path = checkpoint / f"layer{layer + 1}_pending.json"
        if pending_path.exists():
            pending = json.loads(pending_path.read_text(encoding="utf-8"))
            print(f"layer {layer + 1}: reusing saved clustering and {len(pending['summaries'])} summaries")
        else:
            layer_report: dict = {}
            clusters = cluster_layer(layer_embs, [n.text for n in layer_nodes], layer_report)
            pending = {"clusters": clusters, "kept_whole": layer_report.get("kept_whole", 0), "summaries": {}}
            pending_path.write_text(json.dumps(pending, ensure_ascii=False), encoding="utf-8")
        clusters = pending["clusters"]
        if len(clusters) <= 1:
            break
        groups = [[layer_nodes[i] for i in idx] for idx in clusters]
        todo = [k for k in range(len(groups)) if str(k) not in pending["summaries"]]
        print(f"layer {layer + 1}: {len(groups)} clusters, {len(todo)} to summarize")
        cut = summarize_groups(llm, groups, todo, pending, pending_path, settings)
        summaries = [pending["summaries"][str(k)] for k in range(len(groups))]
        print(f"layer {layer + 1}: {cut} summaries hit the token limit")
        report["kept_whole"] = report.get("kept_whole", 0) + pending["kept_whole"]
        layer += 1
        parents = [
            make_parent(f"L{layer}-{k:04d}", layer, g, s) for k, (g, s) in enumerate(zip(groups, summaries))
        ]
        parent_embs = embedder.encode([p.text for p in parents])
        all_nodes += parents
        all_embs.append(parent_embs)
        layer_nodes, layer_embs = parents, parent_embs
        write_index(
            checkpoint, all_nodes, np.vstack(all_embs),
            partial=True, layers_done=layer, clusters_kept_whole=report.get("kept_whole", 0),
        )
        pending_path.unlink()
        print(f"layer {layer}: checkpoint saved ({len(all_nodes)} nodes)")

    return all_nodes, np.vstack(all_embs)


def main() -> None:
    settings = get_settings()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--chunks", default=str(settings.data_dir / "processed" / "chunks.jsonl"))
    ap.add_argument("--out", default=str(settings.index_dir))
    ap.add_argument("--flat-only", action="store_true")
    ap.add_argument("--resume", action="store_true", help=f"continue from --out/{CHECKPOINT_DIR}")
    args = ap.parse_args()
    out = Path(args.out)
    checkpoint = out / CHECKPOINT_DIR
    if not args.resume and checkpoint.exists():
        print(f"fresh build: removing old {checkpoint} (use --resume to continue it instead)")
        shutil.rmtree(checkpoint)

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
    report: dict = {}
    if args.resume:
        saved = IndexStore.load(checkpoint)
        if saved is None:
            raise SystemExit(f"no checkpoint in {checkpoint}")
        if [n.text for n in saved.nodes if n.layer == 0] != [n.text for n in leaves]:
            raise SystemExit("checkpoint leaves differ from --chunks; rebuild without --resume")
        print(f"resuming from {checkpoint}: {len(saved.nodes)} nodes, layers {saved.manifest.get('layers')}")
        report["kept_whole"] = saved.manifest.get("clusters_kept_whole", 0)
        nodes, embs = build_raptor_layers(saved.nodes, saved.embeddings, embedder, settings, checkpoint, report)
    else:
        print(f"embedding {len(leaves)} leaves with {settings.embed_model}")
        leaf_embs = embedder.encode([n.text for n in leaves])
        if args.flat_only:
            nodes, embs = leaves, leaf_embs
        else:
            nodes, embs = build_raptor_layers(leaves, leaf_embs, embedder, settings, checkpoint, report)

    version = write_index(
        out,
        nodes,
        embs,
        embed_model=settings.embed_model,
        summarizer_model=None if args.flat_only else settings.model_label,
        flat_only=args.flat_only,
        clustering=None if args.flat_only else "RAPTOR cluster_utils @ 7da1d48",
        clusters_kept_whole=None if args.flat_only else report.get("kept_whole", 0),
        source_chunks=args.chunks,
    )
    print(f"index {version}: {len(nodes)} nodes -> {out}")
    if not args.flat_only:
        print(f"clusters of 2-4 nodes over 3,500 tokens kept whole: {report.get('kept_whole', 0)}")


if __name__ == "__main__":
    main()
