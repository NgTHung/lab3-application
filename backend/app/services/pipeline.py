"""Question answering pipeline. No HTTP code here: the API routes and the
eval scripts both call `answer()` / `stream()` directly."""

import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass

from app.config import Settings
from app.schemas import (
    AskRequest,
    AskResponse,
    ChatTurn,
    Citation,
    HealthResponse,
    Meta,
    NodeDetail,
    RetrievedNode,
)
from app.services.index_store import IndexStore, Node
from app.services.llm import CallStats
from app.services.prompts import (
    REFUSAL_MARKER,
    TRUNCATION_NOTE,
    condense_messages,
    neutralize,
    reader_messages,
)
from app.services.request_log import RequestLog, Trace
from app.services.retrievers import DENSE_MODES, SUPPORTED_MODES, retrieve
from app.services.tokens import count_tokens

log = logging.getLogger(__name__)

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


class EmptyAnswerError(RuntimeError):
    """The model produced no visible answer (e.g. spent every output token on reasoning)."""


def clean_rewrite(text: str) -> str:
    """First non-empty line of the rewrite, without labels or quotes."""
    for line in neutralize(text).splitlines():
        line = line.strip().strip('"“”\'').strip()
        if ":" in line and line.split(":", 1)[0].strip().upper() in {"CÂU HỎI ĐỘC LẬP", "CÂU HỎI"}:
            line = line.split(":", 1)[1].strip().strip('"“”\'').strip()
        if line:
            return line[:500]
    return ""


@dataclass
class Prepared:
    history: list[ChatTurn]
    query: str  # what retrieval searched with
    hits: list[tuple[Node, float]]

    @property
    def nodes(self) -> list[Node]:
        return [n for n, _ in self.hits]


class Pipeline(BasePipeline):
    def __init__(self, settings: Settings, store: IndexStore | None, embedder, llm):
        self.settings = settings
        self.store = store
        self.embedder = embedder
        self.llm = llm
        self.request_log = RequestLog(settings.data_dir / "requests.jsonl" if settings.request_log else None)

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

    def select_history(self, history: list[ChatTurn]) -> list[ChatTurn]:
        """Newest turns that fit both HISTORY_MAX_TURNS and HISTORY_MAX_TOKENS, oldest first."""
        if self.settings.history_max_turns <= 0:
            return []
        turns = list(history[-self.settings.history_max_turns :])
        sizes = [count_tokens(t.question) + count_tokens(t.answer) for t in turns]
        while turns and sum(sizes) > self.settings.history_max_tokens:
            turns.pop(0)
            sizes.pop(0)
        return turns

    def retrieval_query(self, question: str, history: list[ChatTurn], trace: Trace) -> str:
        """A follow-up like "còn hạn nộp thì sao?" retrieves nothing useful on its own."""
        if not history:
            return question
        if self.settings.condense_with_llm:
            stats = CallStats()
            trace.calls["condense"] = stats
            try:
                with trace.step("condense_ms"):
                    rewritten = clean_rewrite(self.llm.complete(condense_messages(question, history), stats=stats))
                if rewritten and not stats.truncated:
                    return rewritten
                trace.record["condense_fallback"] = "truncated" if stats.truncated else "empty"
            except Exception as exc:
                log.warning("question rewrite failed, using previous question + this one: %s", exc)
                trace.record["condense_fallback"] = f"{type(exc).__name__}: {exc}"[:300]
        return f"{history[-1].question}\n{question}"

    def _prepare(self, req: AskRequest, trace: Trace) -> Prepared:
        self.validate(req)
        history = self.select_history(req.history)
        query = self.retrieval_query(req.question, history, trace)
        qvec = None
        if req.mode in DENSE_MODES:
            with trace.step("embed_ms"):
                qvec = self.embedder.encode([query])[0]
        with trace.step("retrieve_ms"):
            hits = retrieve(req.mode, self.store, qvec, req.budget_tokens, query=query)
        prepared = Prepared(history, query, hits)
        trace.record.update(
            history_used=len(history),
            retrieval_query=query if history else None,
            context_tokens=sum(n.n_tokens for n in prepared.nodes),
            n_nodes=len(hits),
        )
        return prepared

    def _reader_messages(self, req: AskRequest, prep: Prepared, trace: Trace) -> list[dict]:
        messages = reader_messages(req.question, prep.nodes, prep.history, brief=self.settings.brief_thinking)
        trace.record["prompt_tokens_est"] = sum(count_tokens(m["content"]) for m in messages)
        return messages

    def _check_answer(self, answer: str, stats: CallStats) -> None:
        if answer:
            return
        if stats.truncated or stats.ended_in_thinking:
            raise EmptyAnswerError(
                f"The model spent all {self.settings.llm_max_tokens} output tokens on reasoning and "
                "gave no answer. Try again, ask a shorter question, or raise LLM_MAX_TOKENS."
            )
        raise EmptyAnswerError("The model returned an empty answer")

    def _build_response(
        self, req: AskRequest, prep: Prepared, answer: str, stats: CallStats, trace: Trace
    ) -> AskResponse:
        nodes = prep.nodes
        refused = is_refusal(answer)
        citations = [] if refused else extract_citations(answer, nodes)
        retrieved = [to_retrieved(n, s) for n, s in prep.hits]
        latency_ms = trace.elapsed_ms()
        queue_ms = sum(call.queue_ms for call in trace.calls.values())
        resp = AskResponse(
            answer=answer,
            refused=refused,
            citations=citations,
            retrieved=retrieved,
            meta=Meta(
                mode=req.mode,
                model=self.settings.model_label,
                index_version=self.store.version,
                latency_ms=latency_ms,
                processing_ms=max(0, latency_ms - queue_ms),
                budget_tokens=req.budget_tokens,
                context_tokens=sum(n.n_tokens for n in nodes),
                request_id=trace.request_id,
                truncated=stats.truncated,
                history_turns=len(prep.history),
                retrieval_query=prep.query if prep.history else None,
            ),
        )
        trace.ok(refused=refused, truncated=stats.truncated, answer_chars=len(answer))
        return resp

    def answer(self, req: AskRequest) -> AskResponse:
        trace = Trace("ask", req)
        try:
            prep = self._prepare(req, trace)
            stats = CallStats()
            trace.calls["answer"] = stats
            answer = self.llm.complete(self._reader_messages(req, prep, trace), stats=stats).strip()
            self._check_answer(answer, stats)
            if stats.truncated:
                answer += TRUNCATION_NOTE
            return self._build_response(req, prep, answer, stats, trace)
        except BaseException as exc:
            trace.fail(exc)
            raise
        finally:
            self.request_log.write(trace)

    def stream(self, req: AskRequest) -> Iterator[StreamEvent]:
        trace = Trace("stream", req)
        try:
            prep = self._prepare(req, trace)
            yield "retrieved", [to_retrieved(n, s).model_dump(mode="json") for n, s in prep.hits]
            stats = CallStats()
            trace.calls["answer"] = stats
            parts: list[str] = []
            for piece in self.llm.stream(self._reader_messages(req, prep, trace), stats=stats):
                parts.append(piece)
                yield "token", {"t": piece}
            answer = "".join(parts).strip()
            self._check_answer(answer, stats)
            if stats.truncated:
                answer += TRUNCATION_NOTE
                yield "token", {"t": TRUNCATION_NOTE}
            yield "done", self._build_response(req, prep, answer, stats, trace).model_dump(mode="json")
        except BaseException as exc:
            trace.fail(exc)
            raise
        finally:
            self.request_log.write(trace)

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
