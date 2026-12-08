from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """All runtime configuration. Values come from env vars or backend/.env."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Mock mode: canned responses, no index / embedder / LLM needed.
    mock: bool = False
    mock_delay_ms: int = 600

    # Any OpenAI-compatible endpoint (Featherless, OpenRouter, Ollama /v1, ...).
    llm_provider: str = "featherless"
    llm_base_url: str = "https://api.featherless.ai/v1"
    llm_api_key: str = ""
    llm_model: str = "zai-org/GLM-5.3-Flash"
    llm_timeout_s: float = 120.0
    # Thinking tokens count toward this limit, and GLM thinking cannot be turned off.
    llm_max_tokens: int = 2048
    llm_concurrency: int = 15
    # Provider-specific extras, e.g. {"chat_template_kwargs": {"enable_thinking": false}}
    llm_extra_body: dict = {}
    # Sent as the top-level `reasoning_effort` field (e.g. "low"); empty = provider default.
    # Not every provider or model honors it; scripts/reasoning_bench.py measures the effect.
    llm_reasoning_effort: str = "high"
    # Some chat templates write <think> into the prompt, so the model's output has only
    # the closing </think>. "yes" = this template does that, "no" = it never does,
    # "auto" = learn it from the first finished call (streams before that are held back
    # until the first tag, so reasoning never reaches the user).
    llm_think_prefill: Literal["auto", "yes", "no"] = "auto"
    # Adds a "think briefly" instruction to the reader prompt.
    brief_thinking: bool = False

    embed_model: str = "BAAI/bge-m3"
    embed_device: str = "cpu"

    data_dir: Path = BACKEND_DIR / "data"
    index_dir: Path = BACKEND_DIR / "index"
    pdf_filename: str = "sotay.pdf"
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"

    default_budget_tokens: int = 3000

    # Multi-turn chat: only the newest turns that fit both limits reach the model.
    history_max_turns: int = 4
    history_max_tokens: int = 1500
    # Rewrite a follow-up into a standalone question before retrieval (one extra LLM call).
    # When false, or when the rewrite fails, retrieval uses the previous question + this one.
    condense_with_llm: bool = True

    # One JSON line per /ask request in data_dir/requests.jsonl (timings, finish reason, errors).
    request_log: bool = True
    cors_origins: list[str] = ["http://localhost:5173"]

    @property
    def model_label(self) -> str:
        return f"{self.llm_provider}/{self.llm_model}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
