"""Okapi BM25 over the index nodes, in plain NumPy (no extra dependency).

Vietnamese writes one syllable per space-separated word, and many terms are
two syllables ("học phí", "hoãn thi"). Each text is therefore indexed as its
lowercased syllables plus every pair of adjacent syllables, so a query for
"học phí" ranks chunks containing that phrase above chunks that only contain
"học" and "phí" far apart.
"""

import re
import unicodedata

import numpy as np

_WORD = re.compile(r"\w+")


def tokenize(text: str) -> list[str]:
    words = _WORD.findall(unicodedata.normalize("NFC", text).lower())
    return words + [f"{a} {b}" for a, b in zip(words, words[1:])]


class BM25:
    """Okapi BM25 with the non-negative IDF used by Lucene.

    k1 and b are the usual defaults (Robertson & Zaragoza, 2009).
    """

    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        docs = [tokenize(t) for t in texts]
        self.n_docs = len(docs)
        lengths = np.array([len(d) for d in docs], dtype=np.float32)
        avg = float(lengths.mean()) if len(docs) and lengths.mean() > 0 else 1.0
        # Per-document length normalization, precomputed: k1 * (1 - b + b * len / avg)
        self._norm = k1 * (1 - b + b * lengths / avg)

        # term -> (doc indices, term frequencies)
        postings: dict[str, dict[int, int]] = {}
        for i, doc in enumerate(docs):
            for term in doc:
                counts = postings.setdefault(term, {})
                counts[i] = counts.get(i, 0) + 1
        self._postings = {
            term: (np.fromiter(c.keys(), dtype=np.int64), np.fromiter(c.values(), dtype=np.float32))
            for term, c in postings.items()
        }

    def idf(self, term: str) -> float:
        df = len(self._postings[term][0]) if term in self._postings else 0
        return float(np.log((self.n_docs - df + 0.5) / (df + 0.5) + 1.0))

    def scores(self, query: str) -> np.ndarray:
        """BM25 score of every document for `query`; 0 where no query term occurs."""
        out = np.zeros(self.n_docs, dtype=np.float32)
        for term in set(tokenize(query)):
            if term not in self._postings:
                continue
            idx, tf = self._postings[term]
            out[idx] += self.idf(term) * tf * (self.k1 + 1) / (tf + self._norm[idx])
        return out
