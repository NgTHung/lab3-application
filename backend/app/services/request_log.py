"""Per-request trace written to data/requests.jsonl, for finding out why an answer was slow
or failed after the fact. One JSON object per line; read it with scripts/request_stats.py."""

import json
import logging
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.schemas import AskRequest

log = logging.getLogger(__name__)


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


class Trace:
    """Collects timings and details of one /ask request."""

    def __init__(self, endpoint: str, req: AskRequest):
        self.request_id = new_request_id()
        self.started = time.perf_counter()
        self.record: dict = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "request_id": self.request_id,
            "endpoint": endpoint,
            "status": "running",
            "question": req.question,
            "mode": req.mode,
            "budget_tokens": req.budget_tokens,
            "history_in": len(req.history),
        }
        self.steps: dict[str, int] = {}
        self.calls: dict = {}  # name -> CallStats

    @contextmanager
    def step(self, name: str):
        t = time.perf_counter()
        try:
            yield
        finally:
            self.steps[name] = int((time.perf_counter() - t) * 1000)

    def elapsed_ms(self) -> int:
        return int((time.perf_counter() - self.started) * 1000)

    def ok(self, **fields) -> None:
        self.record.update(status="ok", **fields)

    def fail(self, exc: BaseException) -> None:
        if isinstance(exc, GeneratorExit):
            self.record["status"] = "cancelled"  # client closed the stream
        else:
            self.record.update(status="error", error=f"{type(exc).__name__}: {exc}"[:1000])

    def finish(self) -> dict:
        self.record["total_ms"] = self.elapsed_ms()
        self.record["steps_ms"] = self.steps
        for name, stats in self.calls.items():
            self.record[f"llm_{name}"] = stats.as_dict()
        return self.record


class RequestLog:
    def __init__(self, path: Path | None):
        self.path = path
        self._lock = threading.Lock()

    def write(self, trace: Trace) -> None:
        record = trace.finish()
        answer = record.get("llm_answer") or {}
        log.info(
            "%s %s %s total=%.1fs queue=%.1fs first_token=%s llm=%.1fs finish=%s",
            record["endpoint"],
            record["request_id"],
            record["status"],
            record["total_ms"] / 1000,
            (answer.get("queue_ms") or 0) / 1000,
            f"{answer['first_token_ms'] / 1000:.1f}s" if answer.get("first_token_ms") is not None else "-",
            (answer.get("llm_ms") or 0) / 1000,
            answer.get("finish_reason"),
        )
        if self.path is None:
            return
        try:
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as exc:  # logging must never break answering
            log.warning("could not write request log %s: %s", self.path, exc)
