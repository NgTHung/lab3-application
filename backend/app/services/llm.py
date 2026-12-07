"""OpenAI-compatible chat client. Switch provider via LLM_BASE_URL / LLM_MODEL."""

import re
import threading
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass

from openai import OpenAI

from app.config import Settings

_THINK_BLOCK = re.compile(r"<think>.*?</think>\s*", re.DOTALL)
OPEN_TAG, CLOSE_TAG = "<think>", "</think>"


def strip_thinking(text: str, opened: bool = False) -> str:
    """Remove reasoning from a complete response.

    opened=True means the chat template already wrote <think> into the prompt,
    so the response starts inside the reasoning even though it has no open tag.
    """
    if opened:
        text = OPEN_TAG + text
    text = _THINK_BLOCK.sub("", text)
    if CLOSE_TAG in text:  # template opened <think> for us; only the close tag is visible
        text = text.split(CLOSE_TAG, 1)[1]
    if OPEN_TAG in text:  # cut off while still thinking: everything after the tag is reasoning
        text = text.split(OPEN_TAG, 1)[0]
    return text.strip()


def opens_with_close_tag(text: str) -> bool:
    """True when </think> shows up before any <think>: the template opened the block."""
    close = text.find(CLOSE_TAG)
    if close < 0:
        return False
    open_ = text.find(OPEN_TAG)
    return open_ < 0 or close < open_


def _ms(seconds: float) -> int:
    return int(seconds * 1000)


def _reasoning(obj) -> str:
    """Reasoning text some providers send in a separate field instead of <think> tags."""
    return getattr(obj, "reasoning_content", None) or getattr(obj, "reasoning", None) or ""


@dataclass
class CallStats:
    """What happened during one LLM call. Filled in by LLMClient, written to the request log.

    Times after queue_ms are measured from the moment the call got an LLM slot.
    """

    queue_ms: int = 0  # waiting for a free slot (LLM_CONCURRENCY)
    first_chunk_ms: int | None = None  # provider started responding (stream only)
    first_token_ms: int | None = None  # first visible answer text (stream only)
    llm_ms: int = 0  # until the provider finished
    finish_reason: str | None = None  # "length" = hit max_tokens
    completion_tokens: int | None = None  # from provider usage, when it sends one
    thinking_chars: int = 0
    answer_chars: int = 0
    ended_in_thinking: bool = False  # output stopped inside a <think> block

    @property
    def truncated(self) -> bool:
        return self.finish_reason == "length"

    def as_dict(self) -> dict:
        return asdict(self)


def _partial_suffix(buf: str, tag: str) -> int:
    """Length of the longest suffix of buf that is a proper prefix of tag."""
    for k in range(min(len(tag) - 1, len(buf)), 0, -1):
        if buf.endswith(tag[:k]):
            return k
    return 0


class ThinkFilter:
    """Removes <think>...</think> spans from a token stream, even when tags
    are split across chunks. `dropped` counts the characters removed.

    `opened` says whether the chat template already wrote <think> into the
    prompt, in which case the model only ever writes the closing tag:
      True   start inside the reasoning and drop everything up to </think>.
      False  start in the answer; only explicit <think> blocks are removed.
      None   unknown: hold the output back until the first tag decides it
             (a bare </think> means the template opened the block), or until
             `release()` / the end of the stream says there was no reasoning.
    """

    def __init__(self, opened: bool | None = False):
        self.buf = ""
        self.undecided = opened is None
        self.in_think = bool(opened)
        self.dropped = 0
        self.saw_open = False
        self.saw_bare_close = False  # </think> with no <think> before it

    def release(self) -> None:
        """Stop holding back: the provider sends reasoning in a separate field."""
        self.undecided = False

    def feed(self, chunk: str) -> str:
        self.buf += chunk
        out: list[str] = []
        if self.undecided and not self._decide():
            return ""
        while True:
            if self.in_think:
                i = self.buf.find(CLOSE_TAG)
                if i < 0:
                    keep = _partial_suffix(self.buf, CLOSE_TAG)
                    self.dropped += len(self.buf) - keep
                    self.buf = self.buf[len(self.buf) - keep :]
                    return "".join(out)
                self.dropped += i
                self.buf = self.buf[i + len(CLOSE_TAG) :].lstrip()
                self.in_think = False
            else:
                o, c = self.buf.find(OPEN_TAG), self.buf.find(CLOSE_TAG)
                if c >= 0 and (o < 0 or c < o):
                    # Stray close tag: the text before it was reasoning we could not
                    # recognize in time. It has been sent already; at least drop the tag.
                    self.saw_bare_close = True
                    out.append(self.buf[:c])
                    self.buf = self.buf[c + len(CLOSE_TAG) :].lstrip()
                    continue
                if o < 0:
                    keep = max(_partial_suffix(self.buf, OPEN_TAG), _partial_suffix(self.buf, CLOSE_TAG))
                    out.append(self.buf[: len(self.buf) - keep])
                    self.buf = self.buf[len(self.buf) - keep :]
                    return "".join(out)
                self.saw_open = True
                out.append(self.buf[:o])
                self.buf = self.buf[o + len(OPEN_TAG) :]
                self.in_think = True

    def _decide(self) -> bool:
        """While undecided, look for the first tag. Returns True once decided."""
        o, c = self.buf.find(OPEN_TAG), self.buf.find(CLOSE_TAG)
        if c >= 0 and (o < 0 or c < o):  # template opened the block: all before is reasoning
            self.saw_bare_close = True
            self.dropped += c
            self.buf = self.buf[c + len(CLOSE_TAG) :].lstrip()
        elif o < 0:
            return False
        self.undecided = False
        return True

    @property
    def ended_in_think(self) -> bool:
        return self.in_think

    def flush(self) -> str:
        # Still undecided at the end: no tag at all, so the whole output is the answer.
        if self.in_think:
            self.dropped += len(self.buf)
            rest = ""
        else:
            rest = self.buf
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
        # Does the chat template write <think> into the prompt? None = not known yet.
        self.template_opens_think: bool | None = {"yes": True, "no": False}.get(settings.llm_think_prefill)

    def _learn(self, bare_close: bool, saw_open: bool, saw_text: bool, finish_reason: str | None) -> None:
        """LLM_THINK_PREFILL=auto: learn from finished calls whether the template opens <think>.

        A template that opens the block forces the model to close it, so a call that
        finished normally without a bare </think> proves the template does not.
        """
        if self.settings.llm_think_prefill != "auto":
            return
        if bare_close:
            self.template_opens_think = True
        elif self.template_opens_think is None and (saw_open or (saw_text and finish_reason == "stop")):
            self.template_opens_think = False

    def _kwargs(self, max_tokens: int | None) -> dict:
        kwargs: dict = {
            "model": self.settings.llm_model,
            "temperature": 0,
            "max_tokens": max_tokens or self.settings.llm_max_tokens,
        }
        if self.settings.llm_reasoning_effort:
            kwargs["reasoning_effort"] = self.settings.llm_reasoning_effort
        if self.settings.llm_extra_body:
            kwargs["extra_body"] = self.settings.llm_extra_body
        return kwargs

    def complete(
        self, messages: list[dict], max_tokens: int | None = None, stats: CallStats | None = None
    ) -> str:
        stats = stats if stats is not None else CallStats()
        waited = time.perf_counter()
        with self._slots:
            start = time.perf_counter()
            stats.queue_ms = _ms(start - waited)
            try:
                resp = self.client.chat.completions.create(messages=messages, **self._kwargs(max_tokens))
            finally:
                stats.llm_ms = _ms(time.perf_counter() - start)
        choice = resp.choices[0]
        raw = choice.message.content or ""
        opened = bool(self.template_opens_think)
        text = strip_thinking(raw, opened=opened)
        stats.finish_reason = choice.finish_reason
        stats.completion_tokens = resp.usage.completion_tokens if resp.usage else None
        stats.thinking_chars = len(_reasoning(choice.message)) + len(raw.strip()) - len(text)
        stats.answer_chars = len(text)
        seen = OPEN_TAG + raw if opened else raw
        stats.ended_in_thinking = seen.rfind(OPEN_TAG) > seen.rfind(CLOSE_TAG)
        self._learn(opens_with_close_tag(raw), OPEN_TAG in raw, bool(raw.strip()), choice.finish_reason)
        return text

    def stream(
        self, messages: list[dict], max_tokens: int | None = None, stats: CallStats | None = None
    ) -> Iterator[str]:
        stats = stats if stats is not None else CallStats()
        flt = ThinkFilter(opened=self.template_opens_think)
        saw_text = False

        def visible(piece: str, start: float) -> str:
            if piece:
                if stats.first_token_ms is None:
                    stats.first_token_ms = _ms(time.perf_counter() - start)
                stats.answer_chars += len(piece)
            return piece

        waited = time.perf_counter()
        with self._slots:
            start = time.perf_counter()
            stats.queue_ms = _ms(start - waited)
            try:
                # Closing the stream (client went away) also closes the provider connection.
                with self.client.chat.completions.create(
                    messages=messages, stream=True, **self._kwargs(max_tokens)
                ) as chunks:
                    for chunk in chunks:
                        if stats.first_chunk_ms is None:
                            stats.first_chunk_ms = _ms(time.perf_counter() - start)
                        if getattr(chunk, "usage", None):
                            stats.completion_tokens = chunk.usage.completion_tokens
                        if not chunk.choices:
                            continue
                        choice = chunk.choices[0]
                        if choice.finish_reason:
                            stats.finish_reason = choice.finish_reason
                        reasoning = _reasoning(choice.delta)
                        if reasoning:
                            stats.thinking_chars += len(reasoning)
                            flt.release()  # provider separates reasoning: content is the answer
                        content = choice.delta.content or ""
                        saw_text = saw_text or bool(content.strip())
                        piece = visible(flt.feed(content), start)
                        if piece:
                            yield piece
            finally:
                stats.llm_ms = _ms(time.perf_counter() - start)
        stats.ended_in_thinking = flt.ended_in_think
        tail = visible(flt.flush(), start)
        stats.thinking_chars += flt.dropped
        self._learn(flt.saw_bare_close, flt.saw_open, saw_text, stats.finish_reason)
        if tail:
            yield tail
