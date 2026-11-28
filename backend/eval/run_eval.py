"""Run the QA set through the pipeline for each retrieval mode.

Writes results/{mode}_{index_version}.jsonl (full AskResponse per question) and
prints gold-page recall plus refusal accuracy. Grading answer correctness is
done separately by the test-set owner from these files.

QA line format: see contracts/qa.example.jsonl
Usage (from backend/):  uv run python -m eval.run_eval --qa eval/data/qa.jsonl --modes raptor,flat
"""

import argparse
import json
from pathlib import Path

from app.config import BACKEND_DIR, get_settings
from app.schemas import AskRequest
from app.services.factory import build_pipeline


def main() -> None:
    settings = get_settings()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--qa", default=str(BACKEND_DIR / "eval" / "data" / "qa.jsonl"))
    ap.add_argument("--modes", default="raptor,flat")
    ap.add_argument("--budget", type=int, default=settings.default_budget_tokens)
    ap.add_argument("--out", default=str(BACKEND_DIR / "eval" / "results"))
    ap.add_argument("--limit", type=int, default=0, help="only the first N questions (0 = all)")
    args = ap.parse_args()

    with open(args.qa, encoding="utf-8") as f:
        qa = [json.loads(line) for line in f if line.strip()]
    if args.limit:
        qa = qa[: args.limit]

    pipeline = build_pipeline(settings)
    version = pipeline.health().index_version or "none"
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    for mode in args.modes.split(","):
        out_path = out_dir / f"{mode}_{version}.jsonl"
        hits = answerable = refusal_ok = unanswerable = errors = 0
        with open(out_path, "w", encoding="utf-8") as out:
            for item in qa:
                record = {"id": item["id"], "type": item.get("type"), "gold_pages": item.get("gold_pages", [])}
                try:
                    resp = pipeline.answer(AskRequest(question=item["question"], mode=mode, budget_tokens=args.budget))
                    record["response"] = resp.model_dump(mode="json")
                    retrieved_pages = {p for r in resp.retrieved for p in r.pages}
                    if item.get("type") == "unanswerable":
                        unanswerable += 1
                        refusal_ok += resp.refused
                    else:
                        answerable += 1
                        hit = bool(retrieved_pages & set(record["gold_pages"]))
                        record["gold_page_hit"] = hit
                        hits += hit
                except Exception as exc:  # keep going; one bad question must not kill the run
                    errors += 1
                    record["error"] = str(exc)
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                print(f"[{mode}] {item['id']}", "ERROR" if "error" in record else "ok")

        recall = hits / answerable if answerable else 0.0
        refusal = refusal_ok / unanswerable if unanswerable else 0.0
        print(
            f"== {mode}: gold-page recall {recall:.3f} ({hits}/{answerable}), "
            f"refusal acc {refusal:.3f} ({refusal_ok}/{unanswerable}), errors {errors} -> {out_path}"
        )


if __name__ == "__main__":
    main()
