"""On-disk index format.

index/
  nodes.jsonl      one Node per line; row i matches embeddings[i]
  embeddings.npy   float32 [N, d], L2-normalized
  manifest.json    index_version, embed_model, summarizer_model, layer counts, ...
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from functools import cached_property
from pathlib import Path

import numpy as np

from app.services.bm25 import BM25

NODES_FILE = "nodes.jsonl"
EMB_FILE = "embeddings.npy"
MANIFEST_FILE = "manifest.json"


@dataclass
class Node:
    node_id: str
    layer: int
    text: str
    pages: list[int]  # printed page numbers
    pdf_pages: list[int]  # 1-based PDF pages
    section: str
    n_tokens: int
    children: list[str] = field(default_factory=list)


class IndexStore:
    def __init__(self, nodes: list[Node], embeddings: np.ndarray, manifest: dict):
        if len(nodes) != embeddings.shape[0]:
            raise ValueError(f"{len(nodes)} nodes but {embeddings.shape[0]} embeddings")
        self.nodes = nodes
        self.embeddings = embeddings
        self.manifest = manifest
        self.by_id = {n.node_id: n for n in nodes}
        self.layers = np.array([n.layer for n in nodes])
        self.n_tokens = np.array([n.n_tokens for n in nodes])

    @cached_property
    def bm25(self) -> BM25:
        """Lexical index over every node (leaves and summaries), built on first use."""
        return BM25([n.text for n in self.nodes])

    @property
    def version(self) -> str:
        return self.manifest.get("index_version", "unknown")

    @classmethod
    def load(cls, index_dir: Path) -> "IndexStore | None":
        paths = [index_dir / f for f in (NODES_FILE, EMB_FILE, MANIFEST_FILE)]
        if not all(p.exists() for p in paths):
            return None
        with open(paths[0], encoding="utf-8") as f:
            nodes = [Node(**json.loads(line)) for line in f if line.strip()]
        embeddings = np.load(paths[1]).astype(np.float32)
        manifest = json.loads(paths[2].read_text(encoding="utf-8"))
        return cls(nodes, embeddings, manifest)


def write_index(index_dir: Path, nodes: list[Node], embeddings: np.ndarray, **manifest_extra) -> str:
    """Write the index and return its version hash."""
    index_dir.mkdir(parents=True, exist_ok=True)
    nodes_blob = "\n".join(json.dumps(asdict(n), ensure_ascii=False) for n in nodes) + "\n"
    embeddings = np.ascontiguousarray(embeddings, dtype=np.float32)
    version = hashlib.sha256(nodes_blob.encode("utf-8") + embeddings.tobytes()).hexdigest()[:12]

    (index_dir / NODES_FILE).write_text(nodes_blob, encoding="utf-8")
    np.save(index_dir / EMB_FILE, embeddings)
    layer_counts: dict[str, int] = {}
    for n in nodes:
        layer_counts[str(n.layer)] = layer_counts.get(str(n.layer), 0) + 1
    manifest = {
        "index_version": version,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "n_nodes": len(nodes),
        "layers": layer_counts,
        "embedding_dim": int(embeddings.shape[1]),
        **manifest_extra,
    }
    (index_dir / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return version
