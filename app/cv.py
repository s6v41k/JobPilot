"""Reading a CV file (PDF or plain text) into clean text.

Only text-based PDFs work: a scanned image has no text layer, and we say so clearly
instead of failing silently. Everything stays on this computer.
"""
from __future__ import annotations

import io
import re

from pypdf import PdfReader

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PAGES = 10
MAX_CHARS = 20000


class CVError(Exception):
    """The CV could not be read. The message is meant for the user."""


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ----------------------------------------------------------------------------- reading order of a PDF page
# Many CV templates (Canva, Word design templates) put the text in separate boxes, and the PDF stores the boxes in
# ANY order: the plain text of such a CV mixes the columns (the employer comes after the duties, the school after the
# skills ...). The language model then files things under the wrong heading. So we read a page the way a person does:
# in "layout" mode every word keeps its place on the page, then we cut the page into columns and blocks and read them
# column by column, top to bottom. No rule here knows anything about a particular CV.
MIN_GUTTER = 3             # blank characters in a row (over the whole height) that separate two columns


def _blank_runs(flags: list[bool], inside_only: bool = True) -> list[tuple[int, int]]:
    """Runs [start, end) of True in `flags`. With inside_only the leading and trailing runs are ignored."""
    runs, start = [], None
    for i, flag in enumerate(flags + [False]):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            runs.append((start, i))
            start = None
    if inside_only:
        runs = [r for r in runs if r[0] > 0 and r[1] < len(flags)]
    return runs


def _widest_gutter(lines: list[str]) -> tuple[int, int] | None:
    """The widest vertical band (at least MIN_GUTTER characters) that is empty in every line, between two texts."""
    width = max((len(line) for line in lines), default=0)
    padded = [line.ljust(width) for line in lines]
    empty = [all(line[i] == " " for line in padded) for i in range(width)]
    # the text must exist on both sides of the band
    runs = [r for r in _blank_runs(empty) if r[1] - r[0] >= MIN_GUTTER]
    return max(runs, key=lambda r: r[1] - r[0]) if runs else None


def _blocks(lines: list[str]) -> list[str]:
    """Cut a block of layout text into columns and bands and return the pieces in reading order."""
    while lines and not lines[0].strip():
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    if not lines:
        return []
    gutter = _widest_gutter(lines)
    if gutter:                                              # two columns side by side: left first, then right
        width = max(len(line) for line in lines)
        padded = [line.ljust(width) for line in lines]
        return _blocks([line[:gutter[0]] for line in padded]) + _blocks([line[gutter[1]:] for line in padded])
    # No column gutter over the whole height. A full-width header (the name) may cross the columns below it:
    # cut at the first blank line after which the rest does have a gutter, and read the header first.
    for i, line in enumerate(lines):
        if not line.strip() and 0 < i < len(lines) - 1:
            above, below = lines[:i], lines[i + 1:]
            if _widest_gutter(below) and not _widest_gutter(above):
                return _blocks(above) + _blocks(below)
    return ["\n".join(line.rstrip() for line in lines)]


def reading_order(layout_text: str) -> str:
    """Text of one page in 'layout' mode -> the same words in reading order (columns one after the other)."""
    pieces = _blocks(layout_text.replace("\t", " ").split("\n"))
    return "\n\n".join(re.sub(r"(?m)^[ ]+", "", piece) for piece in pieces)


def _page_text(page) -> str:
    """The text of a PDF page in reading order; falls back to the plain text when layout mode fails or loses words."""
    plain = page.extract_text() or ""
    try:
        ordered = reading_order(page.extract_text(extraction_mode="layout") or "")
    except Exception:
        return plain
    words = lambda text: len(re.findall(r"\w+", text))                    # noqa: E731
    return ordered if words(ordered) >= 0.9 * words(plain) else plain


def read_cv(data: bytes, filename: str = "") -> str:
    """Return the text of an uploaded CV. Raises CVError with a helpful message."""
    if not data:
        raise CVError("The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise CVError("The file is too large (max 5 MB).")
    name = filename.lower()
    if name.endswith(".pdf") or data[:5] == b"%PDF-":
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise CVError("The PDF is password protected. Remove the password and upload it again.")
            pages = [_page_text(page) for page in reader.pages[:MAX_PAGES]]
        except CVError:
            raise
        except Exception:
            raise CVError("This PDF could not be read. Try exporting it again, or paste the text instead.") from None
        text = clean_text("\n\n".join(pages))
        if len(text) < 30:
            raise CVError("No text found in this PDF (it may be a scan). "
                          "Paste the CV text instead, or export a text-based PDF.")
    else:
        if b"\x00" in data[:2000]:                  # NUL bytes mean a binary file, not text
            raise CVError("This file type is not supported. Upload a PDF or a .txt file.")
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                text = clean_text(data.decode(encoding))
                break
            except UnicodeDecodeError:
                continue
        else:
            raise CVError("This file type is not supported. Upload a PDF or a .txt file.")
        if len(text) < 30:
            raise CVError("The CV text is too short to analyse.")
    return text[:MAX_CHARS]
