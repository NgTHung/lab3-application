"""Step 1: PDF -> data/processed/pages.jsonl

Each record: {pdf_page, page, section, paragraphs: [str], has_tables, needs_ocr}
Table rows become paragraphs of the form "label | content | score".

Usage (from backend/):  uv run python -m indexing.extract
"""

import argparse
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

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


# The bus-route pages (PDF 148-156) use a font whose text layer drops the
# circumflex and misplaces tone marks. The damage is limited to a few label
# words, so they are repaired with a fixed list (checked against the rendered page).
BROKEN_GLYPHS = [
    ("đo \u0323ng", "động"),
    ("Thơì", "Thời"),
    ("chuyén", "chuyến"),
    ("cać h", "cách"),
    ("cho \u0303", "chỗ"),
    ("Cư \u0323ly", "Cự ly"),
    ("Só chuyến", "Số chuyến"),
]
COMBINING = re.compile("[\u0300-\u036f]")


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\u00ad", "")
    text = re.sub(r"\s+", " ", text).strip()
    for bad, good in BROKEN_GLYPHS:
        text = text.replace(bad, good)
    return text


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


def join_cell(cell: str) -> str:
    return " ".join(clean_text(line) for line in cell.splitlines() if line.strip())


def table_rows(rows: list[list[str | None]]) -> list[str]:
    """Serialize table rows as "label | content | score" so cells that belong
    together stay together. A None cell is part of a merged cell: in the first
    column it repeats the row label above (e.g. sub-items of "1.7."), elsewhere
    it is skipped."""
    out: list[str] = []
    label = ""
    for row in rows:
        cells: list[str] = []
        for j, cell in enumerate(row):
            if cell is None:
                if j == 0 and label:
                    cells.append(label)
                continue
            text = join_cell(cell)
            if j == 0:
                label = text
            if text:
                cells.append(text)
        if cells:
            out.append(" | ".join(cells))
    return out


def page_paragraphs(lines: list[Line], tables: list[tuple[float, float, float, float, list]]) -> list[str]:
    """Body text around the tables, in top-to-bottom order. Lines whose center
    falls inside a table are dropped; the table contributes its rows instead."""

    def inside(ln: Line, bbox) -> bool:
        cx, cy = (ln.x0 + ln.x1) / 2, (ln.y0 + ln.y1) / 2
        return bbox[0] <= cx <= bbox[2] and bbox[1] <= cy <= bbox[3]

    body = [ln for ln in lines if not any(inside(ln, t[:4]) for t in tables)]
    paragraphs: list[str] = []
    for x0, y0, x1, y1, rows in sorted(tables, key=lambda t: t[1]):
        above = [ln for ln in body if ln.y0 < y0]
        body = [ln for ln in body if ln.y0 >= y0]
        if above:
            paragraphs += merge_paragraphs(above)
        paragraphs += table_rows(rows)
    if body:
        paragraphs += merge_paragraphs(body)
    return paragraphs


def load_override(path: Path) -> tuple[dict, list[str]]:
    """Read a page override (see data/overrides/README.md): optional
    `key: value` front matter between --- lines, then paragraphs separated by
    blank lines. Line breaks inside a paragraph are kept."""
    text = unicodedata.normalize("NFC", path.read_text(encoding="utf-8")).replace("\r\n", "\n")
    meta: dict = {}
    if text.startswith("---\n"):
        header, text = text[4:].split("\n---\n", 1)
        for line in header.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip()] = value.strip()
    paragraphs = [
        "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in block.splitlines() if ln.strip())
        for block in re.split(r"\n\s*\n", text)
    ]
    return meta, [para for para in paragraphs if para]


def extract(pdf_path, overrides_dir: Path | None = None) -> list[dict]:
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
            tables = [(*t.bbox, t.extract()) for t in page.find_tables().tables]
            paragraphs = page_paragraphs(lines, tables)
            override = overrides_dir / f"p{pdf_page:03d}.md" if overrides_dir else None
            if override is not None and override.exists():
                meta, paragraphs = load_override(override)
                if "page" in meta:
                    printed = int(meta["page"])
            if printed is None:
                printed = max(0, pdf_page - PAGE_OFFSET)
            records.append(
                {
                    "pdf_page": pdf_page,
                    "page": printed,
                    "section": section_for_page(printed),
                    "paragraphs": paragraphs,
                    "has_tables": bool(tables),
                    "needs_ocr": not paragraphs,
                    "override": override is not None and override.exists(),
                }
            )
    return records


def main() -> None:
    settings = get_settings()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdf", default=str(settings.data_dir / "raw" / settings.pdf_filename))
    ap.add_argument("--out", default=str(settings.data_dir / "processed" / "pages.jsonl"))
    ap.add_argument("--overrides", default=str(settings.data_dir / "overrides"))
    args = ap.parse_args()

    records = extract(args.pdf, Path(args.overrides))
    with open(args.out, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    empty = [r["pdf_page"] for r in records if r["needs_ocr"]]
    words = sum(len(p.split()) for r in records for p in r["paragraphs"])
    print(f"{len(records)} pages, {words} words -> {args.out}")
    overridden = [r["pdf_page"] for r in records if r["override"]]
    if overridden:
        print(f"Pages taken from {args.overrides}: {overridden}")
    if empty:
        print(f"Pages with no text layer (need OCR or a vision model): {empty}")
    damaged = [r["pdf_page"] for r in records if any(COMBINING.search(p) for p in r["paragraphs"])]
    if damaged:
        print(f"Pages with unrepaired diacritics (extend BROKEN_GLYPHS): {damaged}")


if __name__ == "__main__":
    main()
