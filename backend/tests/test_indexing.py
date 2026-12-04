from indexing.chunk import chunk, split_long
from indexing.extract import Line, clean_text, load_override, merge_paragraphs, table_rows


def test_table_rows_keep_cells_together_and_repeat_merged_labels():
    rows = [
        ["1.7.", "Là thành viên trong Ban tổ chức:", None],
        [None, "- Ban tổ chức", "+ 10 điểm/hoạt\nđộng"],
        ["", "trình, cuộc thi", ""],
    ]
    assert table_rows(rows) == [
        "1.7. | Là thành viên trong Ban tổ chức:",
        "1.7. | - Ban tổ chức | + 10 điểm/hoạt động",
        "trình, cuộc thi",
    ]


def test_clean_text_repairs_bus_page_glyphs():
    raw = "Só chuyén: 70 Thơì gian hoạt đo ̣ng Loại xe: 26 cho ̃ Cư ̣ly: 29 km Giãn cać h"
    assert clean_text(raw) == "Số chuyến: 70 Thời gian hoạt động Loại xe: 26 chỗ Cự ly: 29 km Giãn cách"


def test_split_long_keeps_calendar_lines_whole():
    lines = [f"{d}/11 - {d + 6}/11/2023: THI GIỮA HK1 (K2022) và một số nội dung khác" for d in range(1, 25)]
    pieces = split_long("\n".join(lines), max_tokens=80)
    assert len(pieces) > 1
    assert [ln for piece in pieces for ln in piece.split("\n")] == lines


def test_load_override(tmp_path):
    path = tmp_path / "p043.md"
    path.write_text("---\npage: 42\nsource: test\n---\nTiêu đề\nDòng 2\n\n- a\n- b\n", encoding="utf-8")
    meta, paragraphs = load_override(path)
    assert meta == {"page": "42", "source": "test"}
    assert paragraphs == ["Tiêu đề\nDòng 2", "- a\n- b"]


def test_merge_paragraphs_rebuilds_justified_lines():
    lines = [
        Line(64, 28, 399, 41, "1. Những trường hợp đột xuất (ví dụ như: ốm"),
        Line(35, 45, 399, 58, "đau, tai nạn) không thể dự thi cuối học kỳ, sinh"),
        Line(35, 62, 247, 75, "viên sẽ được xem xét."),
        Line(64, 79, 399, 92, "2. Điểm của học phần hoãn thi được ký hiệu I."),
        Line(64, 96, 300, 109, "Điều 13. Công nhận kết quả học tập"),
    ]
    assert merge_paragraphs(lines) == [
        "1. Những trường hợp đột xuất (ví dụ như: ốm đau, tai nạn) không thể dự thi cuối học kỳ, sinh viên sẽ được xem xét.",
        "2. Điểm của học phần hoãn thi được ký hiệu I.",
        "Điều 13. Công nhận kết quả học tập",
    ]


def test_chunk_splits_on_articles_and_keeps_pages():
    pages = [
        {"pdf_page": 62, "page": 61, "section": "Quy chế", "paragraphs": ["Điều 12. Hoãn thi", "1. Nội dung A."]},
        {"pdf_page": 63, "page": 62, "section": "Quy chế", "paragraphs": ["2. Nội dung B.", "Điều 13. Miễn học", "1. C."]},
    ]
    chunks = chunk(pages, max_tokens=250)
    assert [c["path"] for c in chunks] == ["Quy chế > Điều 12. Hoãn thi", "Quy chế > Điều 13. Miễn học"]
    assert chunks[0]["pages"] == [61, 62]
    assert chunks[0]["text"].startswith("[Quy chế > Điều 12. Hoãn thi]\n")
