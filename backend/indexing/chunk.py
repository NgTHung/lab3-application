"""Step 2: pages.jsonl -> chunks.jsonl (structure-aware leaf chunks)

A new chunk starts at every section change and every "Điều N." heading, so
one chunk never mixes two articles. Paragraphs are packed up to --max-tokens;
an oversized paragraph is split on sentence boundaries. Each chunk text is
prefixed with its breadcrumb, e.g. "[Quy chế Đào tạo ... > Điều 12. Hoãn thi]".

Usage (from backend/):  uv run python -m indexing.chunk --max-tokens 250
"""

import argparse
import json
import re
from dataclasses import dataclass, field

from app.config import get_settings
from app.services.tokens import count_tokens

ARTICLE = re.compile(r"^Điều\s+\d+[a-z]?\.\s")
# No ":" here: "Loại xe: 26 chỗ" or "13/9/2023: Thi Anh văn" must stay in one piece.
SENTENCE_END = re.compile(r"(?<=[.;!?])\s+")


@dataclass
class Draft:
    path: str
    section: str
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)
    pdf_pages: list[int] = field(default_factory=list)
    tokens: int = 0

    def add(self, para: str, page: int, pdf_page: int, tokens: int) -> None:
        self.paragraphs.append(para)
        self.tokens += tokens
        if page not in self.pages:
            self.pages.append(page)
            self.pdf_pages.append(pdf_page)


def heading(para: str, limit: int = 90) -> str:
    first = para.split("\n", 1)[0]
    return first if len(first) <= limit else first[:limit].rsplit(" ", 1)[0] + "…"


def _pack(units: list[str], sep: str, max_tokens: int) -> list[str]:
    pieces, current = [], ""
    for unit in units:
        candidate = f"{current}{sep}{unit}" if current else unit
        if current and count_tokens(candidate) > max_tokens:
            pieces.append(current)
            current = unit
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def split_long(para: str, max_tokens: int) -> list[str]:
    """Split an oversized paragraph. Multi-line paragraphs (lists, calendars)
    break between lines; a single line breaks between sentences. A single
    sentence longer than the budget is kept whole."""
    if "\n" in para:
        lines: list[str] = []
        for line in para.split("\n"):
            lines += split_long(line, max_tokens) if count_tokens(line) > max_tokens else [line]
        return _pack(lines, "\n", max_tokens)
    return _pack(SENTENCE_END.split(para), " ", max_tokens)


def chunk(pages: list[dict], max_tokens: int) -> list[dict]:
    chunks: list[dict] = []
    draft: Draft | None = None
    section, article = None, None

    def flush():
        nonlocal draft
        if draft and draft.paragraphs:
            text = f"[{draft.path}]\n" + "\n".join(draft.paragraphs)
            chunks.append(
                {
                    "chunk_id": f"c{len(chunks):04d}",
                    "path": draft.path,
                    "section": draft.section,
                    "text": text,
                    "pages": draft.pages,
                    "pdf_pages": draft.pdf_pages,
                    "n_tokens": count_tokens(text),
                }
            )
        draft = None

    for page in pages:
        if page["section"] != section:
            flush()
            section, article = page["section"], None
        for para in page["paragraphs"]:
            if ARTICLE.match(para):
                flush()
                article = heading(para)
            path = f"{section} > {article}" if article else section
            # The breadcrumb prefix counts toward the chunk size too.
            body_budget = max(50, max_tokens - count_tokens(f"[{path}]\n"))
            for piece in split_long(para, body_budget) if count_tokens(para) > body_budget else [para]:
                tokens = count_tokens(piece) + 1  # +1 for the joining newline
                if draft and (draft.path != path or draft.tokens + tokens > body_budget):
                    flush()
                if draft is None:
                    draft = Draft(path=path, section=section)
                draft.add(piece, page["page"], page["pdf_page"], tokens)
    flush()
    return chunks


def main() -> None:
    settings = get_settings()
    processed = settings.data_dir / "processed"
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pages", default=str(processed / "pages.jsonl"))
    ap.add_argument("--out", default=str(processed / "chunks.jsonl"))
    ap.add_argument("--max-tokens", type=int, default=250)
    args = ap.parse_args()

    with open(args.pages, encoding="utf-8") as f:
        pages = [json.loads(line) for line in f if line.strip()]
    chunks = chunk(pages, args.max_tokens)
    with open(args.out, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    sizes = sorted(c["n_tokens"] for c in chunks)
    print(
        f"{len(chunks)} chunks -> {args.out} | tokens min {sizes[0]}, "
        f"median {sizes[len(sizes) // 2]}, max {sizes[-1]}"
    )


if __name__ == "__main__":
    main()
