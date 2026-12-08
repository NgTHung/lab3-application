import re

from app.schemas import ChatTurn
from app.services.index_store import Node

REFUSAL = "Sổ tay không đề cập đến nội dung này."
REFUSAL_MARKER = "Sổ tay không đề cập"
TRUNCATION_NOTE = "\n\n(Câu trả lời bị cắt ngắn vì vượt quá giới hạn độ dài.)"

READER_SYSTEM = f"""Bạn là trợ lý trả lời câu hỏi về Sổ tay Sinh viên năm học 2023-2024 của Trường Đại học Khoa học tự nhiên, ĐHQG-HCM.
Quy tắc:
- Chỉ dùng thông tin trong phần NGỮ CẢNH. Không dùng kiến thức bên ngoài.
- Các lượt hỏi đáp trước (nếu có) chỉ dùng để hiểu câu hỏi hiện tại đang nói về điều gì. Mọi thông tin trong câu trả lời phải lấy từ NGỮ CẢNH.
- Giữ nguyên số liệu, thời hạn, điều kiện và số điều khoản (ví dụ "Điều 12") như trong ngữ cảnh.
- Sau mỗi ý, ghi nguồn bằng số thứ tự đoạn trong ngoặc vuông, ví dụ [1] hoặc [2][3].
- Nếu ngữ cảnh không chứa câu trả lời, chỉ trả lời đúng một câu: "{REFUSAL}"
- Trả lời bằng tiếng Việt, ngắn gọn, rõ ràng."""

BRIEF_THINKING_RULE = (
    "\n- Suy nghĩ thật ngắn gọn trước khi trả lời (think briefly): chỉ xác định đoạn ngữ cảnh "
    "liên quan rồi trả lời ngay, không phân tích hay kiểm tra lại dài dòng."
)

CONDENSE_SYSTEM = """Bạn viết lại câu hỏi tiếp nối trong một cuộc hội thoại thành một câu hỏi độc lập, \
đủ ý để hiểu mà không cần đọc hội thoại. Giữ nguyên ý của người hỏi, bằng tiếng Việt.
Chỉ trả về đúng một câu hỏi. Không trả lời, không giải thích."""

SUMMARY_SYSTEM = "Bạn tóm tắt văn bản quy chế, quy định dành cho sinh viên."
SUMMARY_USER = """Viết bản tóm tắt cho các đoạn sau, giữ lại càng nhiều chi tiết quan trọng càng tốt, \
đặc biệt là số liệu, thời hạn, điều kiện và số điều khoản (Điều N).

{text}"""

_CITE_MARK = re.compile(r"\s*\[\d+\]")


def strip_citations(answer: str) -> str:
    """Drop [n] markers from an earlier answer: they pointed at that turn's context, not this one."""
    return _CITE_MARK.sub("", answer).replace(TRUNCATION_NOTE.strip(), "").strip()


def format_context(nodes: list[Node]) -> str:
    blocks = []
    for i, node in enumerate(nodes, start=1):
        pages = ", ".join(str(p) for p in node.pages[:5])
        kind = " (tóm tắt)" if node.layer > 0 else ""
        blocks.append(f"[{i}] {node.section}; tr. {pages}{kind}\n{node.text}")
    return "\n\n".join(blocks)


def history_messages(history: list[ChatTurn]) -> list[dict]:
    messages = []
    for turn in history:
        messages.append({"role": "user", "content": turn.question})
        messages.append({"role": "assistant", "content": strip_citations(turn.answer)})
    return messages


def reader_messages(
    question: str, nodes: list[Node], history: list[ChatTurn] | None = None, brief: bool = False
) -> list[dict]:
    user = f"NGỮ CẢNH:\n{format_context(nodes)}\n\nCÂU HỎI: {question}"
    system = READER_SYSTEM + BRIEF_THINKING_RULE if brief else READER_SYSTEM
    return [
        {"role": "system", "content": system},
        *history_messages(history or []),
        {"role": "user", "content": user},
    ]


def condense_messages(question: str, history: list[ChatTurn], answer_chars: int = 400) -> list[dict]:
    lines = []
    for turn in history:
        answer = strip_citations(turn.answer)
        if len(answer) > answer_chars:
            answer = answer[:answer_chars] + "..."
        lines.append(f"Sinh viên: {turn.question}\nTrợ lý: {answer}")
    user = "HỘI THOẠI:\n" +"\n\n".join(lines) + f"\n\nCÂU HỎI TIẾP THEO: {question}\n\nCÂU HỎI ĐỘC LẬP:"
    return [{"role": "system", "content": CONDENSE_SYSTEM}, {"role": "user", "content": user}]


def summary_messages(texts: list[str]) -> list[dict]:
    return [
        {"role": "system", "content": SUMMARY_SYSTEM},
        {"role": "user", "content": SUMMARY_USER.format(text="\n\n".join(texts))},
    ]
