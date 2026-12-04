# Page overrides

`indexing.extract` uses `pNNN.md` (NNN = 1-based PDF page) instead of the PDF text
for that page. Use an override only when the PDF text layer is missing or unusable.

Format: optional front matter, then paragraphs separated by blank lines.
Line breaks inside a paragraph are kept.

```
---
page: 42                # printed page number (needed when the PDF has none or a wrong one)
source: how the text was produced and checked
---
First paragraph.

Second paragraph.
```

| File | Why | Source |
|---|---|---|
| p043.md, p044.md, p045.md | Image-only pages (no text layer). The hidden page numbers are wrong (44, 45, 44) | LlamaParse v2 `agentic` draft (2026-11-28), corrected by hand against the page image |
| p047.md | Two-column calendar: date and event got merged across entries | LlamaParse v2 `agentic` table, checked against the PDF text |
| p048.md | Same calendar layout, one merged entry | PDF text layer, split by hand |

LlamaParse was used once, offline, for these drafts. It is not a dependency of the pipeline.

Known gap: the grade of the Huân chương Lao động badge on p043/p044 is too blurry to
read (II or III), so the overrides mention the medal without a grade.
