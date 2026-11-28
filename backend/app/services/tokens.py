from functools import lru_cache


@lru_cache(maxsize=1)
def _encoder():
    try:
        import tiktoken

        return tiktoken.get_encoding("cl100k_base")
    except Exception:  # tiktoken missing or encoding download failed
        return None


def count_tokens(text: str) -> int:
    """Token count used for chunk sizes and the retrieval budget.

    Uses cl100k_base (same family as the RAPTOR reference code). Falls back to
    ~2 tokens per word, a rough average for Vietnamese.
    """
    enc = _encoder()
    if enc is not None:
        return len(enc.encode(text))
    return max(1, round(len(text.split()) * 2))
