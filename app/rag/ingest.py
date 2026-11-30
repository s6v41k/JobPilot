"""Step 1 of RAG: read knowledge/*.md and cut every file into small passages ("chunks").

A chunk is one `## section` of a file. Small passages are better than whole files: the model gets only the
paragraph that answers the question, and the prompt stays short (this laptop has no GPU).
Every file starts with a `Source: ...` line and a `Checked: <date>` line: they travel with every chunk, so
the answer can name where a fact comes from.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from app.config import ROOT_DIR

KNOWLEDGE_DIR = ROOT_DIR / "knowledge"
MAX_CHUNK_WORDS = 220            # a longer section is cut at a paragraph border


@dataclass
class Chunk:
    source: str                  # file name, e.g. "flexi_jobs.md"
    title: str                   # the first line of the file
    section: str                 # the `##` heading
    text: str                    # the passage itself
    origin: str                  # the "Source: ..." and "Checked: ..." lines of the file

    def embed_text(self) -> str:
        """What is turned into a vector: the heading is part of the meaning, so it is included."""
        return f"{self.title} - {self.section}\n{self.text}"


def _split_long(text: str) -> list[str]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    parts: list[str] = []
    current: list[str] = []
    for paragraph in paragraphs:
        if current and sum(len(p.split()) for p in current) + len(paragraph.split()) > MAX_CHUNK_WORDS:
            parts.append("\n\n".join(current))
            current = []
        current.append(paragraph)
    if current:
        parts.append("\n\n".join(current))
    return parts


def chunks_of_file(path: Path) -> list[Chunk]:
    """Cut one markdown file into chunks. A file without `##` sections becomes one chunk."""
    raw = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    title_match = re.match(r"\s*#\s+(.+)", raw)
    title = title_match.group(1).strip() if title_match else path.stem
    pieces = re.split(r"^##\s+", raw, flags=re.MULTILINE)
    intro = pieces[0]
    origin = " ".join(line.strip() for line in intro.splitlines()
                      if line.lower().startswith(("source:", "checked:")))
    chunks: list[Chunk] = []
    for piece in pieces[1:]:
        heading, _, body = piece.partition("\n")
        for part in _split_long(body):
            chunks.append(Chunk(path.name, title, heading.strip(), part, origin))
    if not chunks and raw.strip():
        chunks.append(Chunk(path.name, title, title, intro.strip(), origin))
    return chunks


def load_chunks(directory: Path | None = None) -> list[Chunk]:
    """All chunks of all knowledge files (sorted by file name, so the order is always the same)."""
    folder = directory or KNOWLEDGE_DIR
    chunks: list[Chunk] = []
    for path in sorted(folder.glob("*.md")):
        try:
            chunks += chunks_of_file(path)
        except OSError:
            continue                              # an unreadable file must not break the search
    return chunks
