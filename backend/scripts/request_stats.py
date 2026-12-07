"""Summarize data/requests.jsonl: where the time went for slow answers.

Usage (from backend/, or inside the container):
    uv run python -m scripts.request_stats                  # summary + 10 slowest
    uv run python -m scripts.request_stats --since 2026-12-07 --slowest 20
    uv run python -m scripts.request_stats --id 3f9c0a1b2c4d  # one request in full
    docker compose exec app python -m scripts.request_stats

Columns, in seconds: queue = waiting for a free LLM slot (LLM_CONCURRENCY),
rewrite = turning a follow-up into a standalone question (extra LLM call),
1st chunk = provider started responding, 1st token = first visible answer text
(the gap between the two is mostly the model thinking), llm = whole answer call.
"""

import argparse
import json
import sys
from pathlib import Path

from app.config import get_settings


def seconds(ms) -> str:
    return "-" if ms is None else f"{ms / 1000:.1f}"


def percentile(values: list[int], p: float) -> int:
    values = sorted(values)
    return values[min(len(values) - 1, int(p * len(values)))]


def load(path: Path, since: str | None) -> list[dict]:
    if not path.exists():
        sys.exit(f"No request log at {path}")
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if since is None or record.get("ts", "") >= since:
            records.append(record)
    return records


def row(r: dict) -> str:
    answer = r.get("llm_answer") or {}
    condense = (r.get("llm_condense") or {})
    rewrite = (condense.get("queue_ms") or 0) + (condense.get("llm_ms") or 0) if condense else None
    question = r.get("question", "").replace("\n", " ")
    return (
        f"{r.get('ts', '')[:19]:19} {r.get('request_id', ''):12} {r.get('status', ''):9} "
        f"{seconds(r.get('total_ms')):>6} {seconds(answer.get('queue_ms')):>6} {seconds(rewrite):>7} "
        f"{seconds(answer.get('first_chunk_ms')):>9} {seconds(answer.get('first_token_ms')):>9} "
        f"{seconds(answer.get('llm_ms')):>6} {str(answer.get('finish_reason') or '-'):7} "
        f"{answer.get('thinking_chars', 0):>6}  {question[:60]}"
    )


HEADER = (
    f"{'time (UTC)':19} {'id':12} {'status':9} {'total':>6} {'queue':>6} {'rewrite':>7} "
    f"{'1st chunk':>9} {'1st token':>9} {'llm':>6} {'finish':7} {'think':>6}  question"
)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=get_settings().data_dir / "requests.jsonl")
    ap.add_argument("--since", help="ISO date/time prefix, e.g. 2026-12-07 or 2026-12-07T13")
    ap.add_argument("--slowest", type=int, default=10)
    ap.add_argument("--id", help="print one request in full")
    args = ap.parse_args()

    records = load(args.file, args.since)
    if args.id:
        for r in records:
            if r.get("request_id") == args.id:
                print(json.dumps(r, ensure_ascii=False, indent=2))
                return
        sys.exit(f"No request {args.id}")
    if not records:
        sys.exit("No requests in range")

    by_status: dict[str, int] = {}
    for r in records:
        by_status[r.get("status", "?")] = by_status.get(r.get("status", "?"), 0) + 1
    totals = [r["total_ms"] for r in records if r.get("status") == "ok" and "total_ms" in r]
    print(f"{len(records)} requests: " + ", ".join(f"{k} {v}" for k, v in sorted(by_status.items())))
    if totals:
        print(
            f"ok total time: median {seconds(percentile(totals, 0.5))}s, "
            f"p90 {seconds(percentile(totals, 0.9))}s, max {seconds(max(totals))}s"
        )
    truncated = sum(1 for r in records if r.get("truncated"))
    if truncated:
        print(f"truncated answers: {truncated}")

    print(f"\n{args.slowest} slowest:\n{HEADER}")
    for r in sorted(records, key=lambda r: r.get("total_ms", 0), reverse=True)[: args.slowest]:
        print(row(r))

    errors = [r for r in records if r.get("status") == "error"][-5:]
    if errors:
        print("\nlatest errors:")
        for r in errors:
            print(f"{r.get('ts', '')[:19]} {r.get('request_id')}  {r.get('error')}")


if __name__ == "__main__":
    main()
