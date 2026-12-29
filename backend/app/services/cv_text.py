"""Plain text from PDF and DOCX CVs. Never log what this returns."""

import io
import re
from pathlib import PurePath

from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_CV_BYTES = 5 * 1024 * 1024
MIN_TEXT_CHARS = 200  # less than this is usually a scanned image
ALLOWED_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

_SPACES = re.compile(r"[ \t\xa0]+")  # \xa0: non-breaking space
_BLANKS = re.compile(r"\n{3,}")


class CvTextError(Exception):
    """A message that is safe to show the user."""


def cv_extension(filename: str | None) -> str:
    ext = PurePath(filename or "").suffix.lower()
    if ext not in ALLOWED_TYPES:
        raise CvTextError("Please send your CV as a PDF or Word (.docx) file.")
    return ext


def _tidy(text: str) -> str:
    lines = [_SPACES.sub(" ", line).strip() for line in text.splitlines()]
    return _BLANKS.sub("\n\n", "\n".join(lines)).strip()


def _pdf_text(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise CvTextError("This PDF is password protected. Please send an unlocked copy.")
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except PdfReadError as exc:
        raise CvTextError("I could not open this PDF. Please try another copy.") from exc


def _docx_blocks(parent: object) -> list[str]:
    """Paragraphs and tables in document order; many Ugandan CVs are laid out in tables."""
    out: list[str] = []
    for block in parent.iter_inner_content():  # type: ignore[attr-defined]
        if isinstance(block, Paragraph):
            out.append(block.text)
        elif isinstance(block, Table):
            for row in block.rows:
                cells: list[str] = []
                for cell in row.cells:
                    text = "\n".join(_docx_blocks(cell)).strip()
                    if text and text not in cells:  # merged cells repeat
                        cells.append(text)
                out.append(" | ".join(cells))
    return out


def _docx_text(data: bytes) -> str:
    try:
        doc = DocxDocument(io.BytesIO(data))
    except Exception as exc:  # python-docx raises several types for bad files
        raise CvTextError("I could not open this Word file. Please try another copy.") from exc
    parts: list[str] = []
    for section in doc.sections:
        parts.extend(_docx_blocks(section.header))
    parts.extend(_docx_blocks(doc))
    return "\n".join(parts)


def extract_cv_text(filename: str | None, data: bytes) -> str:
    ext = cv_extension(filename)
    if len(data) > MAX_CV_BYTES:
        raise CvTextError("This file is over 5 MB. Please send a smaller copy.")
    text = _tidy(_pdf_text(data) if ext == ".pdf" else _docx_text(data))
    if len(text) < MIN_TEXT_CHARS:
        raise CvTextError(
            "I could not read enough text from this file. If it is a scanned image, "
            "please send a PDF or Word file with selectable text."
        )
    return text
