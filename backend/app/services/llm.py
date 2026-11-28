"""OpenAI-compatible chat client. Switch provider via LLM_BASE_URL / LLM_MODEL."""

import re
import threading
from collections.abc import Iterator

from openai import OpenAI

from app.config import Settings

_THINK_BLOCK = re.compile(r"<think>.*?</think>\s*", re.DOTALL)
OPEN_TAG, CLOSE_TAG = "<think>", "</think>"


def strip_thinking(text: str) -> str:
    text = _THINK_BLOCK.sub("", text)
    if CLOSE_TAG in text:  # template opened <think> for us; only the close tag is visible
        text = text.split(CLOSE_TAG, 1)[1]
    return text.strip()


def _partial_suffix(buf: str, tag: str) -> int:
    """Length of the longest suffix of buf that is a proper prefix of tag."""
    for k in range(min(len(tag) - 1, len(buf)), 0, -1):
        if buf.endswith(tag[:k]):
            return k
    return 0


class ThinkFilter:
    """Removes <think>...</think> spans from a token stream, even when tags
    are split across chunks."""

    def __init__(self):
        self.buf = ""
        self.in_think = False

    def feed(self, chunk: str) -> str:
        self.buf += chunk
        out: list[str] = []
        while True:
            if self.in_think:
                i = self.buf.find(CLOSE_TAG)
                if i < 0:
                    keep = _partial_suffix(self.buf, CLOSE_TAG)
                    self.buf = self.buf[len(self.buf) - keep :]
                    return "".join(out)
                self.buf = self.buf[i + len(CLOSE_TAG) :].lstrip()
                self.in_think = False
            else:
                i = self.buf.find(OPEN_TAG)
                if i < 0:
                    keep = _partial_suffix(self.buf, OPEN_TAG)
                    out.append(self.buf[: len(self.buf) - keep])
                    self.buf = self.buf[len(self.buf) - keep :]
                    return "".join(out)
                out.append(self.buf[:i])
                self.buf = self.buf[i + len(OPEN_TAG) :]
                self.in_think = True

    def flush(self) -> str:
        rest = "" if self.in_think else self.buf
        self.buf = ""
        return rest


class LLMClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = OpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key or "not-set",
            timeout=settings.llm_timeout_s,
        )
        # Small hosted plans / local models handle few requests at once.
        self._slots = threading.BoundedSemaphore(max(1, settings.llm_concurrency))

    def _kwargs(self, max_tokens: int | None) -> dict:
        kwargs: dict = {
            "model": self.settings.llm_model,
            "temperature": 0,
            "max_tokens": max_tokens or self.settings.llm_max_tokens,
        }
        if self.settings.llm_extra_body:
            kwargs["extra_body"] = self.settings.llm_extra_body
        return kwargs

    def complete(self, messages: list[dict], max_tokens: int | None = None) -> str:
        with self._slots:
            resp = self.client.chat.completions.create(messages=messages, **self._kwargs(max_tokens))
        return strip_thinking(resp.choices[0].message.content or "")

    def stream(self, messages: list[dict], max_tokens: int | None = None) -> Iterator[str]:
        flt = ThinkFilter()
        with self._slots:
            chunks = self.client.chat.completions.create(
                messages=messages, stream=True, **self._kwargs(max_tokens)
            )
            for chunk in chunks:
                if not chunk.choices:
                    continue
                piece = flt.feed(chunk.choices[0].delta.content or "")
                if piece:
                    yield piece
        tail = flt.flush()
        if tail:
            yield tail
