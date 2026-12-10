"""API contract shared with the frontend and the eval scripts.

Any change here must be followed by `uv run python -m scripts.export_openapi`
and `npm run gen` in frontend/, and reviewed by the frontend owner.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

Mode = Literal["raptor", "flat", "bm25", "hybrid"]


class ChatTurn(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(max_length=8000)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    mode: Mode = "raptor"
    budget_tokens: int = Field(default=3000, ge=200, le=16000)
    history: list[ChatTurn] = Field(
        default_factory=list,
        max_length=20,
        description="Earlier turns of this chat, oldest first. The server keeps only the most "
        "recent turns that fit its history limits.",
    )


class Citation(BaseModel):
    node_id: str
    page: int = Field(description="Printed page number in the handbook")
    pdf_page: int = Field(description="1-based PDF page, for sotay.pdf#page=N links")
    section: str
    quote: str


class RetrievedNode(BaseModel):
    node_id: str
    layer: int = Field(description="0 = original chunk, >0 = RAPTOR summary")
    score: float
    text: str
    pages: list[int]
    section: str


class Meta(BaseModel):
    mode: Mode
    model: str
    index_version: str
    latency_ms: int
    budget_tokens: int
    context_tokens: int
    processing_ms: int | None = Field(default=None, ge=0, description="Request time excluding waits for LLM slots")
    request_id: str | None = Field(default=None, description="Matches the line in data/requests.jsonl")
    truncated: bool = Field(default=False, description="The answer hit the output token limit and was cut off")
    history_turns: int = Field(default=0, description="Earlier turns actually sent to the model")
    retrieval_query: str | None = Field(
        default=None, description="Standalone question used for retrieval when history was given"
    )


class AskResponse(BaseModel):
    answer: str
    refused: bool = Field(description="True when the handbook does not cover the question")
    citations: list[Citation]
    retrieved: list[RetrievedNode]
    meta: Meta


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    mock: bool
    index_loaded: bool
    index_version: str | None
    model: str


class NodeDetail(BaseModel):
    node_id: str
    layer: int
    text: str
    pages: list[int]
    section: str
    children: list[str]


class FeedbackRequest(BaseModel):
    question: str
    answer: str
    rating: Literal[1, -1, 0] = Field(description="1 is helpful, -1 is not helpful, 0 withdraws the vote.")
    comment: str | None = None
    meta: Meta | None = None
    feedback_id: str | None = Field(default=None, min_length=1, max_length=128,
                                    description="Stable answer ID. The latest event for this ID is the current vote.")

    @model_validator(mode="after")
    def require_id_for_withdrawal(self) -> "FeedbackRequest":
        if self.rating == 0 and not self.feedback_id:
            raise ValueError("feedback_id is required when withdrawing a vote")
        return self


class FeedbackResponse(BaseModel):
    ok: bool
