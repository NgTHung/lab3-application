"""Convert the curated handbook QA set (data/QA_handbook(face, web).json, PR #11) into the
JSONL format read by eval.run_eval.

Gold pages are the printed page numbers (supporting_printed_pages), the same numbering as
Node.pages in the index. Type is "multi" when the item needs two or more pages, "single"
otherwise, and "unanswerable" when the handbook does not answer it.

Usage (from backend/):  uv run python -m eval.prepare_handbook_qa
"""

import argparse
import json
from pathlib import Path

from app.config import BACKEND_DIR

DEFAULT_SRC = BACKEND_DIR.parent / "data" / "QA_handbook(face, web).json"
DEFAULT_OUT = BACKEND_DIR / "eval" / "data" / "handbook_qa.jsonl"


def convert(item: dict) -> dict:
    answerable = item["answerability"].startswith("answerable")
    if not answerable:
        qtype = "unanswerable"
    elif item["requires_multiple_pages"]:
        qtype = "multi"
    else:
        qtype = "single"
    return {
        "id": item["id"],
        "question": item["question"],
        "gold_answer": item["answer"] if answerable else None,
        "gold_keypoints": item.get("answer_keypoints", []),
        "gold_pages": item["supporting_printed_pages"] if answerable else [],
        "type": qtype,
        "difficulty": item.get("difficulty"),
        "section": "; ".join(e["section_or_rule"] for e in item.get("handbook_evidence", [])) or None,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", default=str(DEFAULT_SRC))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    data = json.loads(Path(args.src).read_text(encoding="utf-8"))
    rows = [convert(item) for item in data["items"]]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    counts = {t: sum(r["type"] == t for r in rows) for t in ("single", "multi", "unanswerable")}
    print(f"{len(rows)} questions {counts} ({data['dataset_id']}) -> {out}")


if __name__ == "__main__":
    main()
