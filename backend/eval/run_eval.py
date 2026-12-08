"""Run the QA set through the pipeline for each retrieval mode.

Each question is asked once per mode, the modes interleaved question by question so a
slowdown at the LLM provider hits every mode alike; --repeats runs the whole set again.
Questions go through Pipeline.stream, the path the web UI uses, one at a time, so the
timings have no queueing in them.

Writes results/{tag}_{index_version}.jsonl (full AskResponse per question, mode and repeat)
and prints, per mode: gold-page recall over all retrieved nodes and over retrieved leaves
only, refusal accuracy, numbers in the answer absent from the context, and latency.
Grading answer correctness is done separately from these files.

QA line format: see contracts/qa.example.jsonl (eval.prepare_handbook_qa writes one).
Usage (from backend/):
    uv run python -m eval.run_eval --qa eval/data/handbook_qa.jsonl --modes raptor,flat --repeats 3
"""

import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

from app.config import BACKEND_DIR, get_settings
from app.schemas import AskRequest
from app.services.factory import build_pipeline
from app.services.prompts import format_context
from scripts.reasoning_bench import unsupported_numbers


class _Ctx:
    """Minimal stand-in for Node so format_context can rebuild the reader's context."""

    def __init__(self, r: dict):
        self.text, self.pages, self.section, self.layer = r["text"], r["pages"], r["section"], r["layer"]
        self.node_id = r["node_id"]


def ask(pipeline, question: str, mode: str, budget: int) -> tuple[dict, int | None, int]:
    """Stream one answer; returns (final AskResponse dict, ms to first token, total ms)."""
    started = time.perf_counter()
    first_token = None
    done = None
    for event, data in pipeline.stream(AskRequest(question=question, mode=mode, budget_tokens=budget)):
        if event == "token" and first_token is None:
            first_token = int((time.perf_counter() - started) * 1000)
        elif event == "done":
            done = data
    return done, first_token, int((time.perf_counter() - started) * 1000)


def score(item: dict, resp: dict) -> dict:
    gold = set(item.get("gold_pages", []))
    retrieved = resp["retrieved"]
    out = {
        "refused": resp["refused"],
        "layers": [r["layer"] for r in retrieved],
        "context_tokens": resp["meta"]["context_tokens"],
        "truncated": resp["meta"]["truncated"],
    }
    # The question counts as context: numbers restated from its scenario are not made up.
    # Numbers the reader computed (e.g. an average) are still flagged; check those by hand.
    context = item["question"] + "\n" + format_context([_Ctx(r) for r in retrieved])
    out["unsupported_numbers"] = [] if resp["refused"] else unsupported_numbers(resp["answer"], context)
    if item.get("type") == "unanswerable":
        out["refusal_ok"] = resp["refused"]
    else:
        out["gold_page_hit"] = any(gold & set(r["pages"]) for r in retrieved)
        out["gold_page_hit_leaf"] = any(gold & set(r["pages"]) for r in retrieved if r["layer"] == 0)
        out["wrong_refusal"] = resp["refused"]
    return out


def pct(values: list[float], p: float) -> float:
    values = sorted(values)
    return values[min(len(values) - 1, int(p * len(values)))]


def summarize(records: list[dict], modes: list[str]) -> None:
    print(f"\n{'mode':7} {'runs':>4} {'err':>3} {'recall':>7} {'leaf rec':>8} {'wrong ref':>9} "
          f"{'unans ok':>8} {'bad num':>7} {'summ/ans':>8} {'ctx tok':>7} "
          f"{'1st tok med':>11} {'total med':>9} {'total p90':>9}")
    for mode in modes:
        rs = [r for r in records if r["mode"] == mode]
        ok = [r for r in rs if "error" not in r]
        ans = [r for r in ok if r["type"] != "unanswerable"]
        una = [r for r in ok if r["type"] == "unanswerable"]
        total = [r["total_ms"] / 1000 for r in ok]
        first = [r["first_token_ms"] / 1000 for r in ok if r["first_token_ms"] is not None]
        recall = sum(r["gold_page_hit"] for r in ans) / len(ans) if ans else 0
        leaf = sum(r["gold_page_hit_leaf"] for r in ans) / len(ans) if ans else 0
        print(
            f"{mode:7} {len(rs):>4} {len(rs) - len(ok):>3} {recall:>7.3f} {leaf:>8.3f} "
            f"{sum(r['wrong_refusal'] for r in ans):>4}/{len(ans):<4} "
            f"{sum(r['refusal_ok'] for r in una):>3}/{len(una):<4} "
            f"{sum(len(r['unsupported_numbers']) for r in ok):>7} "
            f"{statistics.mean(sum(l > 0 for l in r['layers']) for r in ok) if ok else 0:>8.2f} "
            f"{statistics.mean(r['context_tokens'] for r in ok) if ok else 0:>7.0f} "
            f"{statistics.median(first) if first else 0:>11.1f} "
            f"{statistics.median(total) if total else 0:>9.1f} {pct(total, 0.9) if total else 0:>9.1f}"
        )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = get_settings()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--qa", default=str(BACKEND_DIR / "eval" / "data" / "qa.jsonl"))
    ap.add_argument("--modes", default="raptor,flat")
    ap.add_argument("--budget", type=int, default=settings.default_budget_tokens)
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--out", default=str(BACKEND_DIR / "eval" / "results"))
    ap.add_argument("--tag", default="", help="output file prefix (default: eval_<time>)")
    ap.add_argument("--limit", type=int, default=0, help="only the first N questions (0 = all)")
    args = ap.parse_args()

    with open(args.qa, encoding="utf-8") as f:
        qa = [json.loads(line) for line in f if line.strip()]
    if args.limit:
        qa = qa[: args.limit]
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]

    pipeline = build_pipeline(settings)
    version = pipeline.health().index_version or "none"
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = args.tag or f"eval_{datetime.now():%Y%m%d_%H%M%S}"
    out_path = out_dir / f"{tag}_{version}.jsonl"
    print(f"{len(qa)} questions x {len(modes)} modes x {args.repeats} repeats, "
          f"model {settings.model_label}, index {version}, budget {args.budget}")

    records = []
    with open(out_path, "w", encoding="utf-8") as out:
        for rep in range(args.repeats):
            for item in qa:
                for mode in modes:
                    record = {"id": item["id"], "rep": rep, "mode": mode, "type": item.get("type"),
                              "difficulty": item.get("difficulty"), "gold_pages": item.get("gold_pages", []),
                              "model": settings.model_label, "budget_tokens": args.budget}
                    try:
                        resp, first_ms, total_ms = ask(pipeline, item["question"], mode, args.budget)
                        if resp is None:
                            raise RuntimeError("stream ended without a final response")
                        record.update(first_token_ms=first_ms, total_ms=total_ms, **score(item, resp))
                        record["response"] = resp
                    except Exception as exc:  # keep going; one bad question must not kill the run
                        record["error"] = f"{type(exc).__name__}: {exc}"[:500]
                    out.write(json.dumps(record, ensure_ascii=False) + "\n")
                    out.flush()
                    records.append(record)
                    status = "ERROR " + record["error"] if "error" in record else (
                        f"{record['total_ms'] / 1000:.1f}s hit={record.get('gold_page_hit', '-')}"
                        f" refused={record['refused']}")
                    print(f"  rep{rep} {item['id']} {mode:6} {status}", flush=True)

    summarize(records, modes)
    print(f"\nall responses: {out_path}")


if __name__ == "__main__":
    main()
