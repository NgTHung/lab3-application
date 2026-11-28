import json
import logging
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.config import Settings
from app.schemas import (
    AskRequest,
    AskResponse,
    FeedbackRequest,
    FeedbackResponse,
    HealthResponse,
    NodeDetail,
)
from app.services.pipeline import BasePipeline, NotReadyError

log = logging.getLogger(__name__)
router = APIRouter()

ERRORS = {
    501: {"description": "Retrieval mode not implemented yet"},
    502: {"description": "LLM provider error"},
    503: {"description": "Index not built / pipeline not ready"},
}


def get_pipeline(request: Request) -> BasePipeline:
    return request.app.state.pipeline


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


PipelineDep = Annotated[BasePipeline, Depends(get_pipeline)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]


def _validate(pipeline: BasePipeline, req: AskRequest) -> None:
    try:
        pipeline.validate(req)
    except NotReadyError as exc:
        raise HTTPException(503, str(exc)) from exc
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/health", response_model=HealthResponse)
def health(pipeline: PipelineDep) -> HealthResponse:
    return pipeline.health()


@router.post("/ask", response_model=AskResponse, responses=ERRORS)
def ask(req: AskRequest, pipeline: PipelineDep) -> AskResponse:
    _validate(pipeline, req)
    try:
        return pipeline.answer(req)
    except Exception as exc:
        log.exception("ask failed")
        raise HTTPException(502, f"Answer generation failed: {exc}") from exc


@router.post(
    "/ask/stream",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Server-sent events: `retrieved` (RetrievedNode[]), "
            '`token` ({"t": string})*, `done` (AskResponse), or `error` ({"detail": string}).',
            "content": {"text/event-stream": {}},
        },
        **ERRORS,
    },
)
def ask_stream(req: AskRequest, pipeline: PipelineDep) -> StreamingResponse:
    _validate(pipeline, req)

    def events():
        try:
            for event, data in pipeline.stream(req):
                yield _sse(event, data)
        except Exception as exc:
            log.exception("ask_stream failed")
            yield _sse("error", {"detail": f"Answer generation failed: {exc}"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/nodes/{node_id}", response_model=NodeDetail, responses={404: {"description": "Unknown node"}})
def get_node(node_id: str, pipeline: PipelineDep) -> NodeDetail:
    try:
        return pipeline.get_node(node_id)
    except KeyError as exc:
        raise HTTPException(404, f"Unknown node {node_id}") from exc
    except NotReadyError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/feedback", response_model=FeedbackResponse)
def feedback(body: FeedbackRequest, settings: SettingsDep) -> FeedbackResponse:
    record = {"ts": datetime.now(timezone.utc).isoformat(), **body.model_dump(mode="json")}
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    with open(settings.data_dir / "feedback.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return FeedbackResponse(ok=True)
