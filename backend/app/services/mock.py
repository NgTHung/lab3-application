"""Canned responses so the frontend can be built without GPU, index or API key.

Special questions:
  "!refuse"  -> a refusal answer (refused=True, no citations)
  "!truncated" -> an answer cut off at the output limit (meta.truncated=True)
  "!error"   -> the pipeline raises, so the UI can test its error state
"""

import time
from collections.abc import Iterator

from app.config import Settings
from app.schemas import AskRequest, AskResponse, HealthResponse, Meta, NodeDetail
from app.services.index_store import Node
from app.services.pipeline import BasePipeline, StreamEvent, to_citation, to_retrieved
from app.services.prompts import REFUSAL, TRUNCATION_NOTE

MOCK_NODES = [
    Node(
        node_id="L0-0412",
        layer=0,
        text=(
            "[Quy chế Đào tạo > Điều 12. Hoãn thi]\n"
            "1. Những trường hợp đột xuất và có lý do chính đáng (ví dụ như: ốm đau, tai nạn, "
            "hoàn cảnh khó khăn đột xuất) không thể dự thi cuối học kỳ, sinh viên sẽ được xem xét "
            "giải quyết cho hoãn thi.\n2. Điểm của học phần hoãn thi được ký hiệu I (điểm I). Để được "
            "nhận điểm I, sinh viên phải hoàn tất học phí học kỳ và nộp đơn trình bày rõ lý do xin hoãn "
            "thi học phần cùng các giấy tờ xác nhận cần thiết cho Phòng đào tạo trong vòng 05 ngày làm "
            "việc kể từ ngày thi để được xem xét."
        ),
        pages=[61],
        pdf_pages=[62],
        section="Quy chế Đào tạo > Điều 12. Hoãn thi",
        n_tokens=180,
    ),
    Node(
        node_id="L0-0413",
        layer=0,
        text=(
            "[Quy chế Đào tạo > Điều 12. Hoãn thi]\n"
            "3. Sinh viên sẽ không bị điểm không (0) đối với học phần được xét nhận điểm I ở học kỳ đó. "
            "Sinh viên phải nộp đơn đăng ký học lại học phần hoãn thi trong vòng một năm học tiếp theo."
        ),
        pages=[61],
        pdf_pages=[62],
        section="Quy chế Đào tạo > Điều 12. Hoãn thi",
        n_tokens=90,
    ),
    Node(
        node_id="L1-0031",
        layer=1,
        text=(
            "Tóm tắt: Quy chế quy định các trường hợp hoãn thi (điểm I), miễn học và công nhận tín chỉ "
            "(điểm BL, điểm M). Điểm BL và M không tính vào điểm trung bình. Sinh viên hoãn thi phải nộp "
            "đơn trong 05 ngày làm việc và đăng ký học lại trong vòng một năm."
        ),
        pages=[61, 62],
        pdf_pages=[62, 63],
        section="Quy chế Đào tạo",
        n_tokens=110,
        children=["L0-0412", "L0-0413", "L0-0414"],
    ),
    Node(
        node_id="L0-0414",
        layer=0,
        text=(
            "[Quy chế Đào tạo > Điều 13. Công nhận kết quả học tập và chuyển đổi tín chỉ (miễn học)]\n"
            "3. Điểm bảo lưu (BL) và điểm miễn (M) không tính vào điểm trung bình học kỳ và điểm trung "
            "bình tích lũy."
        ),
        pages=[61],
        pdf_pages=[62],
        section="Quy chế Đào tạo > Điều 13. Công nhận kết quả học tập",
        n_tokens=70,
    ),
]
MOCK_SCORES = [0.82, 0.77, 0.71, 0.58]

MOCK_ANSWER = (
    "Sinh viên được xét hoãn thi cuối học kỳ khi có lý do đột xuất và chính đáng như ốm đau, tai nạn "
    "hoặc hoàn cảnh khó khăn đột xuất [1]. Để nhận điểm I, sinh viên phải hoàn tất học phí học kỳ và nộp "
    "đơn kèm giấy tờ xác nhận cho Phòng đào tạo trong vòng 05 ngày làm việc kể từ ngày thi [1]. Sau đó, "
    "sinh viên phải đăng ký học lại học phần này trong vòng một năm học tiếp theo [2]."
)


class MockPipeline(BasePipeline):
    def __init__(self, settings: Settings):
        self.settings = settings
        self.by_id = {n.node_id: n for n in MOCK_NODES}

    def health(self) -> HealthResponse:
        return HealthResponse(
            status="ok", mock=True, index_loaded=True, index_version="mock", model="mock"
        )

    def _sleep(self, fraction: float = 1.0) -> None:
        if self.settings.mock_delay_ms > 0:
            time.sleep(self.settings.mock_delay_ms / 1000 * fraction)

    def _response(self, req: AskRequest) -> AskResponse:
        if req.question.strip() == "!error":
            raise RuntimeError("Mock upstream error (you asked for it with !error)")
        refused = req.question.strip() == "!refuse"
        truncated = req.question.strip() == "!truncated"
        nodes = MOCK_NODES if req.mode == "raptor" else [n for n in MOCK_NODES if n.layer == 0]
        if refused:
            answer = REFUSAL
        elif truncated:
            answer = MOCK_ANSWER[: len(MOCK_ANSWER) // 2].rstrip() + TRUNCATION_NOTE
        else:
            answer = MOCK_ANSWER
        return AskResponse(
            answer=answer,
            refused=refused,
            citations=[] if refused else [to_citation(nodes[0]), to_citation(nodes[1])],
            retrieved=[to_retrieved(n, s) for n, s in zip(nodes, MOCK_SCORES)],
            meta=Meta(
                mode=req.mode,
                model="mock",
                index_version="mock",
                latency_ms=self.settings.mock_delay_ms,
                processing_ms=self.settings.mock_delay_ms,
                request_id="mock",
                truncated=truncated,
                history_turns=min(len(req.history), self.settings.history_max_turns),
                budget_tokens=req.budget_tokens,
                context_tokens=sum(n.n_tokens for n in nodes),
            ),
        )

    def answer(self, req: AskRequest) -> AskResponse:
        self._sleep()
        return self._response(req)

    def stream(self, req: AskRequest) -> Iterator[StreamEvent]:
        resp = self._response(req)
        self._sleep(0.3)
        yield "retrieved", [r.model_dump(mode="json") for r in resp.retrieved]
        words = resp.answer.split(" ")
        for i, word in enumerate(words):
            self._sleep(0.7 / max(1, len(words)))
            yield "token", {"t": word if i == 0 else " " + word}
        yield "done", resp.model_dump(mode="json")

    def get_node(self, node_id: str) -> NodeDetail:
        node = self.by_id[node_id]
        return NodeDetail(
            node_id=node.node_id,
            layer=node.layer,
            text=node.text,
            pages=node.pages,
            section=node.section,
            children=node.children,
        )
