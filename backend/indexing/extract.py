"""Step 1: PDF -> data/processed/pages.jsonl

Each record: {pdf_page, page, section, paragraphs: [str], needs_ocr: bool}

Usage (from backend/):  uv run python -m indexing.extract
"""

import argparse
import json
import re
import unicodedata
from dataclasses import dataclass

from app.config import get_settings
from indexing.toc import PAGE_OFFSET, section_for_page

PAGE_NUMBER = re.compile(r"^\s*\d{1,3}\s*$")
LIST_ITEM = re.compile(r"^(?:[-•+*–]|\d{1,2}[.)]|[a-zđ][.)])\s")
ARTICLE = re.compile(r"^Điều\s+\d+[a-z]?\.\s")


@dataclass
class Line:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    col_right: float = 0.0  # right edge of the column this line sits in


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("­", "")
    return re.sub(r"\s+", " ", text).strip()


def merge_paragraphs(lines: list[Line]) -> list[str]:
    """The PDF stores one block per printed line. Rebuild paragraphs: a line
    continues the previous one when it directly follows it in the same column,
    the previous line was full width (justified text), and it does not start a
    list item or an article heading."""
    for ln in lines:
        ln.col_right = max(o.x1 for o in lines if o.x0 < ln.x1 and o.x1 > ln.x0)

    paragraphs: list[str] = []
    prev: Line | None = None
    for ln in lines:
        height = max(1.0, ln.y1 - ln.y0)
        continues = (
            prev is not None
            and 0 <= ln.y0 - prev.y1 < 0.8 * height  # next line, same column
            and abs(ln.x0 - prev.x0) < 60
            and prev.x1 >= prev.col_right - 25  # previous line was full width
            and not LIST_ITEM.match(ln.text)
            and not ARTICLE.match(ln.text)
        )
        if continues:
            paragraphs[-1] += " " + ln.text
        else:
            paragraphs.append(ln.text)
        prev = ln
    return paragraphs


def extract(pdf_path) -> list[dict]:
    import pymupdf  # installed with `uv sync --extra indexing`

    records = []
    with pymupdf.open(pdf_path) as doc:
        for page in doc:
            pdf_page = page.number + 1
            height = page.rect.height
            printed = None
            lines: list[Line] = []
            for x0, y0, x1, y1, text, _no, block_type in page.get_text("blocks", sort=True):
                if block_type != 0:
                    continue
                if PAGE_NUMBER.match(text) and y0 > height * 0.85:
                    printed = int(text.strip())
                    continue
                cleaned = clean_text(text)
                if cleaned:
                    lines.append(Line(x0, y0, x1, y1, cleaned))
            paragraphs = merge_paragraphs(lines) if lines else []
            if printed is None:
                printed = max(0, pdf_page - PAGE_OFFSET)
            records.append(
                {
                    "pdf_page": pdf_page,
                    "page": printed,
                    "section": section_for_page(printed),
                    "paragraphs": paragraphs,
                    "needs_ocr": not paragraphs,
                }
            )
    return records


def main() -> None:
    settings = get_settings()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdf", default=str(settings.data_dir / "raw" / settings.pdf_filename))
    ap.add_argument("--out", default=str(settings.data_dir / "processed" / "pages.jsonl"))
    args = ap.parse_args()

    records = extract(args.pdf)
    with open(args.out, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    empty = [r["pdf_page"] for r in records if r["needs_ocr"]]
    words = sum(len(p.split()) for r in records for p in r["paragraphs"])
    print(f"{len(records)} pages, {words} words -> {args.out}")
    if empty:
        print(f"Pages with no text layer (need OCR or a vision model): {empty}")


if __name__ == "__main__":
    main()
