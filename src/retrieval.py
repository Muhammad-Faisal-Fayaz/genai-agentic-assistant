"""TF-IDF retrieval over the documents in ``data/`` (Day 2 search).

Day 1's search counted how many query words a line contained, so a
line full of common words ("the", "costs", "in") could outrank the
line that actually answers the question. Day 2 replaces it with the
classic TF-IDF ranking, the light offline cousin of Project 1's
DocuAsk retrieval:

- **TF** (term frequency): a word that appears often in one line
  matters more for that line.
- **IDF** (inverse document frequency): a word that appears in
  *every* line (like "the") tells you nothing, so it counts for
  almost zero; a rare word (like "laptop") counts a lot.
- Lines and the query become small vectors of TF-IDF weights, and
  the score is their **cosine similarity** — 0 means no overlap,
  1 means the same words in the same proportions.

Honest scope: this is TF-IDF, *not* embeddings or ChromaDB. Project 1
already does embeddings + ChromaDB; here the point is a ranking that
runs anywhere with the standard library only — no model download, no
API key, no heavy dependency. Each non-empty line is one chunk, so
results keep Day 1's shape: file, line number, text, score.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from src import config

_WORD_RE = re.compile(r"[a-z0-9]+")

# Words so common they carry no meaning for search. IDF would shrink
# them anyway; dropping them keeps the vectors small and readable.
STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does",
    "for", "from", "how", "i", "in", "is", "it", "me", "my", "of",
    "on", "or", "please", "search", "tell", "the", "to", "what",
    "when", "where", "which", "who", "with",
})


def tokenize(text: str) -> list[str]:
    """Lowercase words/numbers from ``text``, minus stopwords."""
    return [w for w in _WORD_RE.findall(text.lower())
            if w not in STOPWORDS]


def _documents(data_dir: Path) -> list[Path]:
    """Searchable documents: .md/.txt files, but not local working data."""
    docs = [p for p in sorted(data_dir.glob("*.md"))
            if p.name not in ("notes.md",)]
    docs += sorted(data_dir.glob("*.txt"))
    return docs


def _chunks(data_dir: Path) -> list[dict[str, Any]]:
    """One chunk per non-empty line, with file + line number."""
    chunks: list[dict[str, Any]] = []
    for path in _documents(data_dir):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for lineno, line in enumerate(lines, start=1):
            text = line.strip()
            # Headings are titles, not content — a one-word heading
            # would otherwise outrank the line that answers.
            if text and not text.startswith("#"):
                chunks.append({"file": path.name, "line": lineno,
                               "text": text,
                               "tokens": tokenize(text)})
    return [c for c in chunks if c["tokens"]]


def search_documents(query: str, top_k: int = 3,
                     data_dir: str | Path | None = None
                     ) -> list[dict[str, Any]]:
    """Rank document lines for ``query`` with TF-IDF cosine similarity.

    Returns up to ``top_k`` matches — ``{"file", "line", "text",
    "score"}`` with score in 0..1, best first. No overlap at all
    returns an empty list; nothing is ever invented.
    """
    folder = Path(data_dir) if data_dir is not None else config.DATA_DIR
    query_tokens = tokenize(query)
    if not query_tokens:
        return []
    chunks = _chunks(folder)
    if not chunks:
        return []

    # IDF: rare words get a big weight, common words a small one.
    # The +1s keep every weight positive and avoid dividing by zero.
    total = len(chunks)
    doc_freq: Counter[str] = Counter()
    for chunk in chunks:
        doc_freq.update(set(chunk["tokens"]))
    idf = {word: math.log((total + 1) / (count + 1)) + 1.0
           for word, count in doc_freq.items()}

    def vector(tokens: list[str]) -> dict[str, float]:
        counts = Counter(tokens)
        return {word: (count / len(tokens)) * idf.get(word, 0.0)
                for word, count in counts.items()}

    query_vec = vector(query_tokens)
    query_norm = math.sqrt(sum(v * v for v in query_vec.values()))
    if query_norm == 0:
        return []

    scored: list[dict[str, Any]] = []
    for chunk in chunks:
        chunk_vec = vector(chunk["tokens"])
        overlap = set(query_vec) & set(chunk_vec)
        if not overlap:
            continue
        dot = sum(query_vec[w] * chunk_vec[w] for w in overlap)
        chunk_norm = math.sqrt(sum(v * v for v in chunk_vec.values()))
        score = dot / (query_norm * chunk_norm) if chunk_norm else 0.0
        if score > 0:
            scored.append({"file": chunk["file"],
                           "line": chunk["line"],
                           "text": chunk["text"],
                           "score": round(score, 3)})
    scored.sort(key=lambda h: (-h["score"], h["file"], h["line"]))
    return scored[:top_k]
