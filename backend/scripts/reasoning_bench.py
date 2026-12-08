"""Compare ways of shortening the model's thinking on the same questions and context.

Variants:
  none         provider defaults
  effort_low   reasoning_effort="low" (LLM_REASONING_EFFORT)
  brief        "think briefly" rule in the reader prompt (BRIEF_THINKING)
  both         effort_low + brief
  effort_high  reasoning_effort="high" (GLM-5.3 docs list low / high / max, default max)
  high_brief   effort_high + brief

Each question is retrieved once (RAPTOR, default budget), then every variant answers it
with the same context. Calls run in parallel and interleaved, so provider load hits all
variants alike; token counts are the cleaner signal, latency is noisier.

Usage (from backend/, needs the index and LLM_API_KEY):
    uv run python -m scripts.reasoning_bench --repeats 2 --workers 8
Writes every call to eval/results/reasoning_bench_<time>.jsonl.
"""

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from app.config import BACKEND_DIR, get_settings
from app.services.embedder import Embedder
from app.services.index_store import IndexStore
from app.services.llm import CallStats, LLMClient
from app.services.pipeline import extract_citations, is_refusal
from app.services.prompts import reader_messages
from app.services.retrievers import retrieve

VARIANTS = {
    "none": {"effort": "", "brief": False},
    "effort_low": {"effort": "low", "brief": False},
    "brief": {"effort": "", "brief": True},
    "both": {"effort": "low", "brief": True},
    "effort_high": {"effort": "high", "brief": False},
    "high_brief": {"effort": "high", "brief": True},
}

# (question, expected: "answer" or "refuse")
QUESTIONS = [
    ("Sinh viên được hoãn thi cuối học kỳ trong những trường hợp nào?", "answer"),
    ("Điểm BL và điểm M có được tính vào điểm trung bình tích lũy không?", "answer"),
    ("Muốn hoãn thi thì phải nộp đơn trong thời hạn bao lâu và nộp ở đâu?", "answer"),
    ("Khi nào sinh viên bị cảnh báo kết quả học tập?", "answer"),
    ("Sinh viên bị buộc thôi học trong những trường hợp nào?", "answer"),
    ("Điều kiện để được xét công nhận tốt nghiệp là gì?", "answer"),
    ("Mỗi học kỳ sinh viên được đăng ký tối thiểu và tối đa bao nhiêu tín chỉ?", "answer"),
    ("Điểm rèn luyện được đánh giá theo những tiêu chí nào?", "answer"),
    ("Sinh viên được nghỉ học tạm thời trong những trường hợp nào?", "answer"),
    ("Học bổng khuyến khích học tập được xét dựa trên những điều kiện gì?", "answer"),
    ("Học phí của ngành Khoa học máy tính năm 2030 là bao nhiêu?", "refuse"),
    ("Căng tin của trường mở cửa lúc mấy giờ?", "refuse"),
]


def run_one(llm: LLMClient, variant: str, brief: bool, qi: int, question: str, expected: str, hits, rep: int):
    nodes = [n for n, _ in hits]
    stats = CallStats()
    started = time.perf_counter()
    record = {"variant": variant, "q": qi, "rep": rep, "question": question, "expected": expected}
    try:
        answer = llm.complete(reader_messages(question, nodes, brief=brief), stats=stats)
        refused = is_refusal(answer)
        record.update(
            answer=answer,
            refused=refused,
            correct_refusal=refused == (expected == "refuse"),
            cited_pages=sorted({c.page for c in extract_citations(answer, nodes)}) if not refused else [],
        )
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"[:300]
    record["wall_ms"] = int((time.perf_counter() - started) * 1000)
    record["stats"] = stats.as_dict()
    return record


def summarize(records: list[dict], names: list[str]) -> None:
    def med(values):
        values = [v for v in values if v is not None]
        return statistics.median(values) if values else None

    print(f"\n{'variant':11} {'calls':>5} {'err':>3} {'tokens med':>10} {'think chars med':>15} "
          f"{'llm s med':>9} {'llm s max':>9} {'length':>6} {'refusal ok':>10} {'answer chars':>12}")
    for variant in names:
        rs = [r for r in records if r["variant"] == variant]
        ok = [r for r in rs if "error" not in r]
        llm_s = [r["stats"]["llm_ms"] / 1000 for r in ok]
        print(
            f"{variant:11} {len(rs):>5} {len(rs) - len(ok):>3} "
            f"{med([r['stats']['completion_tokens'] for r in ok]) or '-':>10} "
            f"{med([r['stats']['thinking_chars'] for r in ok]) or 0:>15} "
            f"{(med(llm_s) or 0):>9.1f} {(max(llm_s) if llm_s else 0):>9.1f} "
            f"{sum(r['stats']['finish_reason'] == 'length' for r in ok):>6} "
            f"{sum(r['correct_refusal'] for r in ok):>4}/{len(ok):<5} "
            f"{med([len(r['answer']) for r in ok]) or 0:>12}"
        )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--variants", default="none,effort_low,brief,both",
                    help=f"comma-separated, from: {', '.join(VARIANTS)}")
    args = ap.parse_args()

    settings = get_settings()
    store = IndexStore.load(settings.index_dir)
    if store is None:
        sys.exit(f"No index in {settings.index_dir}")
    embedder = Embedder(settings.embed_model, settings.embed_device)
    questions = QUESTIONS[: args.limit] if args.limit else QUESTIONS
    vecs = embedder.encode([q for q, _ in questions])
    contexts = [retrieve("raptor", store, v, settings.default_budget_tokens) for v in vecs]

    names = [n.strip() for n in args.variants.split(",") if n.strip()]
    unknown = set(names) - VARIANTS.keys()
    if unknown:
        sys.exit(f"Unknown variants: {', '.join(sorted(unknown))}")
    clients = {
        name: LLMClient(settings.model_copy(update={"llm_reasoning_effort": VARIANTS[name]["effort"], "llm_concurrency": args.workers}))
        for name in names
    }
    jobs = [
        (name, qi, rep)
        for rep in range(args.repeats)
        for qi in range(len(questions))
        for name in names
    ]
    print(f"{len(jobs)} calls, {args.workers} at a time, model {settings.model_label}")
    with ThreadPoolExecutor(args.workers) as pool:
        futures = [
            pool.submit(run_one, clients[name], name, VARIANTS[name]["brief"], qi, *questions[qi], contexts[qi], rep)
            for name, qi, rep in jobs
        ]
        records = []
        for f in futures:
            r = f.result()
            records.append(r)
            print(f"  {r['variant']:11} q{r['q']:02} rep{r['rep']} "
                  f"{'ERROR ' + r['error'] if 'error' in r else f'{r['stats']['llm_ms'] / 1000:.1f}s'}")

    out = BACKEND_DIR / "eval" / "results" / f"reasoning_bench_{datetime.now():%Y%m%d_%H%M%S}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")
    summarize(records, names)
    print(f"\nall answers: {out}")


if __name__ == "__main__":
    main()
