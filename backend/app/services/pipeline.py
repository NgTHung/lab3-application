"""Question answering pipeline. No HTTP code here: the API routes and the
eval scripts both call `answer()` / `stream()` directly."""

import re
import time
from collections.abc import Iterator

from app.config import Settings
from app.schemas import (
    AskRequest,
    AskResponse,
    Citation,
    HealthResponse,
    Meta,
    NodeDetail,
    RetrievedNode,
)
from app.services.index_store import IndexStore, Node
from app.services.prompts import REFUSAL_MARKER, reader_messages
from app.services.retrievers import SUPPORTED_MODES, retrieve

StreamEvent = tuple[str, dict | list]  # (event name, JSON-serializable data)

_CITE = re.compile(r"\[(\d+)\]")


class NotReadyError(RuntimeError):
    """The pipeline cannot answer yet (e.g. index not built)."""


class BasePipeline:
    def health(self) -> HealthResponse:
        raise NotImplementedError

    def validate(self, req: AskRequest) -> None:
        """Raise NotReadyError / NotImplementedError before any work starts."""

    def answer(self, req: AskRequest) -> AskResponse:
        raise NotImplementedError

    def stream(self, req: AskRequest) -> Iterator[StreamEvent]:
        """Events in order: retrieved -> token* -> done."""
        raise NotImplementedError

    def get_node(self, node_id: str) -> NodeDetail:
        raise NotImplementedError


def to_retrieved(node: Node, score: float) -> RetrievedNode:
    return RetrievedNode(
        node_id=node.node_id,
        layer=node.layer,
        score=round(score, 4),
        text=node.text,
        pages=node.pages,
        section=node.section,
    )


def to_citation(node: Node) -> Citation:
    return Citation(
        node_id=node.node_id,
        page=node.pages[0] if node.pages else 0,
        pdf_page=node.pdf_pages[0] if node.pdf_pages else 1,
        section=node.section,
        quote=node.text[:240],
    )


def is_refusal(answer: str) -> bool:
    return REFUSAL_MARKER.lower() in answer.lower()


def extract_citations(answer: str, nodes: list[Node]) -> list[Citation]:
    """Map [n] markers in the answer to context nodes (1-based, in rank order)."""
    seen: list[int] = []
    for match in _CITE.finditer(answer):
        idx = int(match.group(1)) - 1
        if 0 <= idx < len(nodes) and idx not in seen:
            seen.append(idx)
    if not seen:  # model forgot the markers: fall back to the top-ranked nodes
        seen = list(range(min(2, len(nodes))))
    return [to_citation(nodes[i]) for i in seen]


class Pipeline(BasePipeline):
    def __init__(self, settings: Settings, store: IndexStore | None, embedder, llm):
        self.settings = settings
        self.store = store
        self.embedder = embedder
        self.llm = llm

    def health(self) -> HealthResponse:
        loaded = self.store is not None
        return HealthResponse(
            status="ok" if loaded else "degraded",
            mock=False,
            index_loaded=loaded,
            index_version=self.store.version if loaded else None,
            model=self.settings.model_label,
        )

    def validate(self, req: AskRequest) -> None:
        if self.store is None:
            raise NotReadyError(
                f"Index not found in {self.settings.index_dir}. Run the indexing scripts first."
            )
        if req.mode not in SUPPORTED_MODES:
            raise NotImplementedError(f"Retrieval mode '{req.mode}' is not implemented yet")

    def _retrieve(self, req: AskRequest) -> list[tuple[Node, float]]:
        self.validate(req)
        qvec = self.embedder.encode([req.question])[0]
        return retrieve(req.mode, self.store, qvec, req.budget_tokens)

    def _build_response(self, req, hits, answer, started) -> AskResponse:
        nodes = [n for n, _ in hits]
        refused = is_refusal(answer)
        return AskResponse(
            answer=answer,
            refused=refused,
            citations=[] if refused else extract_citations(answer, nodes),
            retrieved=[to_retrieved(n, s) for n, s in hits],
            meta=Meta(
                mode=req.mode,
                model=self.settings.model_label,
                index_version=self.store.version,
                latency_ms=int((time.perf_counter() - started) * 1000),
                budget_tokens=req.budget_tokens,
                context_tokens=sum(n.n_tokens for n in nodes),
            ),
        )

    def answer(self, req: AskRequest) -> AskResponse:
        started = time.perf_counter()
        hits = self._retrieve(req)
        answer = self.llm.complete(reader_messages(req.question, [n for n, _ in hits]))
        return self._build_response(req, hits, answer, started)

    def stream(self, req: AskRequest) -> Iterator[StreamEvent]:
        started = time.perf_counter()
        hits = self._retrieve(req)
        yield "retrieved", [to_retrieved(n, s).model_dump(mode="json") for n, s in hits]
        parts: list[str] = []
        for piece in self.llm.stream(reader_messages(req.question, [n for n, _ in hits])):
            parts.append(piece)
            yield "token", {"t": piece}
        answer = "".join(parts).strip()
        yield "done", self._build_response(req, hits, answer, started).model_dump(mode="json")

    def get_node(self, node_id: str) -> NodeDetail:
        if self.store is None:
            raise NotReadyError("Index not loaded")
        node = self.store.by_id[node_id]  # KeyError -> 404
        return NodeDetail(
            node_id=node.node_id,
            layer=node.layer,
            text=node.text,
            pages=node.pages,
            section=node.section,
            children=node.children,
        )
