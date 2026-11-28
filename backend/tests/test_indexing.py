from indexing.chunk import chunk
from indexing.extract import Line, merge_paragraphs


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
