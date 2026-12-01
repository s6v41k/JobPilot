"""Step 2 of RAG: find the passages that answer a question.

Normal path: the question and the passages become vectors (embedding model bge-m3, which understands Dutch,
French, English and Russian, so a Dutch question finds an English passage) and the closest passages win.
Passage vectors are cached in SQLite (app/matching.py: embed_cached), so only the question is embedded each time.
Fallback: if the embedding model is not available, plain word overlap is used, so the tool still answers.
"""
from __future__ import annotations

import re
from typing import Any

from app.llm import LLMError
from app.rag.ingest import Chunk, load_chunks

# Measured with bge-m3 on 11 real questions (4 languages) and 6 off-topic ones (docs/experiments_log.md, section 17):
# the best passage of a relevant question scored 0.60-0.79, the best passage of an off-topic question 0.28-0.46.
MIN_SIMILARITY = 0.55          # below this a passage is not about the question
MIN_WORD_OVERLAP = 0.25        # same idea for the word-overlap fallback

_STOP = {"the", "a", "an", "of", "to", "in", "is", "are", "do", "does", "i", "my", "me", "for", "and", "or", "how",
         "what", "can", "on", "at", "be", "it", "you", "your", "with", "that", "this"}


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[^\W\d_]{3,}", text.lower()) if w not in _STOP}


def _by_vectors(question: str, chunks: list[Chunk]) -> list[tuple[float, Chunk]]:
    from app.matching import cosine, embed_cached           # local import: matching needs the database
    vectors = embed_cached([question] + [c.embed_text() for c in chunks])
    query, rest = vectors[0], vectors[1:]
    return [(cosine(query, v), c) for v, c in zip(rest, chunks)]


def _by_words(question: str, chunks: list[Chunk]) -> list[tuple[float, Chunk]]:
    asked = _words(question)
    scored = []
    for c in chunks:
        have = _words(c.embed_text())
        scored.append((len(asked & have) / len(asked) if asked else 0.0, c))
    return scored


def search(question: str, limit: int = 3, chunks: list[Chunk] | None = None) -> dict[str, Any]:
    """The best passages for the question, most similar first.

    Returns {"method": "vectors" | "words", "passages": [{source, title, section, text, origin, score}]}.
    `passages` is empty when nothing in the knowledge files is about the question."""
    chunks = chunks if chunks is not None else load_chunks()
    if not chunks:
        return {"method": "none", "passages": []}
    try:
        scored, method, floor = _by_vectors(question, chunks), "vectors", MIN_SIMILARITY
    except LLMError:
        scored, method, floor = _by_words(question, chunks), "words", MIN_WORD_OVERLAP
    scored.sort(key=lambda pair: pair[0], reverse=True)
    passages = [{"source": c.source, "title": c.title, "section": c.section, "text": c.text, "origin": c.origin,
                 "score": round(float(s), 3)}
                for s, c in scored[:limit] if s >= floor]
    return {"method": method, "passages": passages}
