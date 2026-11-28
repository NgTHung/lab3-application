import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.config import Settings, get_settings
from app.services.factory import build_pipeline

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Load index + embedder once at startup, not per request.
        app.state.settings = settings
        app.state.pipeline = build_pipeline(settings)
        yield

    app = FastAPI(
        title="Sổ tay Sinh viên Q&A",
        version="0.1.0",
        lifespan=lifespan,
        # operationId = function name, so generated client functions are ask(), health(), ...
        generate_unique_id_function=lambda route: route.name,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router, prefix="/api")

    pdf_dir = settings.data_dir / "raw"
    if pdf_dir.is_dir():  # citations link to /static/sotay.pdf#page=N
        app.mount("/static", StaticFiles(directory=pdf_dir), name="static")
    if settings.frontend_dist.is_dir():  # single-process demo: serve the built SPA
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="ui")
    return app


app = create_app()
