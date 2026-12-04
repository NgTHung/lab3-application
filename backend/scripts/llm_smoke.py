"""Smoke test for the configured LLM provider (reads LLM_* from backend/.env).

Sends the reader prompt with a small handbook context, once with a
normal call and once streaming, plus one question the context cannot answer.

Usage (from backend/):  uv run python -m scripts.llm_smoke
"""

import sys
import time

from app.config import get_settings
from app.services.llm import LLMClient
from app.services.mock import MOCK_NODES
from app.services.pipeline import is_refusal
from app.services.prompts import reader_messages


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = get_settings()
    if not settings.llm_api_key and "localhost" not in settings.llm_base_url:
        sys.exit("LLM_API_KEY is empty in backend/.env")
    print(f"provider: {settings.llm_base_url}  model: {settings.llm_model}")
    llm = LLMClient(settings)
    context = [n for n in MOCK_NODES if n.layer == 0]

    t = time.perf_counter()
    answer = llm.complete(reader_messages("Điều kiện để được hoãn thi là gì?", context))
    print(f"\n[complete] {time.perf_counter() - t:.1f}s\n{answer}")

    t = time.perf_counter()
    first = None
    parts = []
    for piece in llm.stream(reader_messages("Nộp đơn hoãn thi trong bao lâu?", context)):
        first = first or time.perf_counter() - t
        parts.append(piece)
    print(f"\n[stream] first token {first or 0:.1f}s, total {time.perf_counter() - t:.1f}s\n{''.join(parts)}")

    t = time.perf_counter()
    off_topic = llm.complete(reader_messages("Học phí ngành Khoa học máy tính năm 2030 là bao nhiêu?", context))
    print(f"\n[unanswerable] {time.perf_counter() - t:.1f}s refused={is_refusal(off_topic)}\n{off_topic}")


if __name__ == "__main__":
    main()
