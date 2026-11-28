import logging

from app.config import Settings
from app.services.index_store import IndexStore
from app.services.pipeline import BasePipeline, Pipeline

log = logging.getLogger(__name__)


def build_pipeline(settings: Settings) -> BasePipeline:
    if settings.mock:
        from app.services.mock import MockPipeline

        log.info("Starting in MOCK mode")
        return MockPipeline(settings)

    from app.services.llm import LLMClient

    store = IndexStore.load(settings.index_dir)
    embedder = None
    if store is None:
        log.warning("No index in %s; /api/ask will return 503 until it is built", settings.index_dir)
    else:
        index_embed = store.manifest.get("embed_model")
        if index_embed and index_embed != settings.embed_model:
            log.warning(
                "Index was built with %s but EMBED_MODEL=%s; retrieval will be wrong",
                index_embed,
                settings.embed_model,
            )
        from app.services.embedder import Embedder

        embedder = Embedder(settings.embed_model, settings.embed_device)
        log.info("Loaded index %s (%d nodes)", store.version, len(store.nodes))
    return Pipeline(settings, store, embedder, LLMClient(settings))
