from app.services.index_store import Node

REFUSAL = "Sổ tay không đề cập đến nội dung này."
REFUSAL_MARKER = "Sổ tay không đề cập"

READER_SYSTEM = f"""Bạn là trợ lý trả lời câu hỏi về Sổ tay Sinh viên năm học 2023-2024 của Trường Đại học Khoa học tự nhiên, ĐHQG-HCM.
Quy tắc:
- Chỉ dùng thông tin trong phần NGỮ CẢNH. Không dùng kiến thức bên ngoài.
- Giữ nguyên số liệu, thời hạn, điều kiện và số điều khoản (ví dụ "Điều 12") như trong ngữ cảnh.
- Sau mỗi ý, ghi nguồn bằng số thứ tự đoạn trong ngoặc vuông, ví dụ [1] hoặc [2][3].
- Nếu ngữ cảnh không chứa câu trả lời, chỉ trả lời đúng một câu: "{REFUSAL}"
- Trả lời bằng tiếng Việt, ngắn gọn, rõ ràng."""

SUMMARY_SYSTEM = "Bạn tóm tắt văn bản quy chế, quy định dành cho sinh viên."
SUMMARY_USER = """Viết bản tóm tắt cho các đoạn sau, giữ lại càng nhiều chi tiết quan trọng càng tốt, \
đặc biệt là số liệu, thời hạn, điều kiện và số điều khoản (Điều N).

{text}"""


def format_context(nodes: list[Node]) -> str:
    blocks = []
    for i, node in enumerate(nodes, start=1):
        pages = ", ".join(str(p) for p in node.pages[:5])
        kind = " (tóm tắt)" if node.layer > 0 else ""
        blocks.append(f"[{i}] {node.section}; tr. {pages}{kind}\n{node.text}")
    return "\n\n".join(blocks)


def reader_messages(question: str, nodes: list[Node]) -> list[dict]:
    user = f"NGỮ CẢNH:\n{format_context(nodes)}\n\nCÂU HỎI: {question}"
    return [{"role": "system", "content": READER_SYSTEM}, {"role": "user", "content": user}]


def summary_messages(texts: list[str]) -> list[dict]:
    return [
        {"role": "system", "content": SUMMARY_SYSTEM},
        {"role": "user", "content": SUMMARY_USER.format(text="\n\n".join(texts))},
    ]
