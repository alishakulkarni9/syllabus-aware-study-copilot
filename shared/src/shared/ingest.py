"""Turn an uploaded PDF into searchable chunks: extract → clean → chunk → embed → store.

Runs in the worker (DESIGN.md §6.1). Designed to be safe to run twice for the same
document: old chunks are deleted before new ones are written, so a retry never
creates duplicates (idempotency).
"""

import io
import logging
import re
import uuid
from dataclasses import dataclass
from typing import Protocol

from pypdf import PdfReader
from sqlalchemy import delete
from sqlalchemy.orm import Session

from shared.jobs import PermanentJobError
from shared.models import Chunk, Course, Document, DocumentFile
from shared.syllabus import mark_syllabus_failed, start_extraction, start_mapping

logger = logging.getLogger(__name__)

MAX_PAGES = 300
# ~2,000 characters ≈ 500 tokens: big enough to hold a full explanation, small enough
# that a search hit points at one specific passage. The overlap means a sentence
# cut at a chunk boundary still appears whole in one of the two chunks.
CHUNK_SIZE = 2000
CHUNK_OVERLAP = 200


class Embedder(Protocol):
    """Anything with this method can embed (the real model, or a fake one in tests)."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class ChunkText:
    page: int  # 1-based, used for citations
    position: int  # order within the document
    text: str


# ---------- Pure steps (no database) ----------


def extract_pages(pdf_bytes: bytes) -> list[str]:
    """Return the cleaned text of each page."""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        if reader.is_encrypted:
            raise PermanentJobError("the PDF is password-protected")
        if len(reader.pages) == 0:
            raise PermanentJobError("the file couldn't be read as a PDF")
        if len(reader.pages) > MAX_PAGES:
            raise PermanentJobError(f"the PDF has more than {MAX_PAGES} pages")
        return [clean_text(page.extract_text() or "") for page in reader.pages]
    except PermanentJobError:
        raise
    except Exception as error:
        # A file pypdf can't parse will never parse, so don't waste retries on it.
        raise PermanentJobError("the file couldn't be read as a PDF") from error


_SPACES = re.compile(r"[ \t\f\v]+")
_BLANK_LINES = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    text = text.replace("\x00", "")  # Postgres text columns can't store NUL characters
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _BLANK_LINES.sub("\n\n", text)  # keep paragraph breaks, drop the rest
    return text.strip()


def chunk_pages(
    pages: list[str], size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
) -> list[ChunkText]:
    """Split each page separately, so every chunk has exactly one page number to cite."""
    chunks: list[ChunkText] = []
    for page_number, text in enumerate(pages, start=1):
        for piece in split_text(text, size, overlap):
            chunks.append(ChunkText(page=page_number, position=len(chunks), text=piece))
    return chunks


def split_text(text: str, size: int, overlap: int) -> list[str]:
    """Cut text into pieces of at most `size` characters, at natural break points."""
    if not text:
        return []
    pieces: list[str] = []
    start = 0
    while True:
        end = min(start + size, len(text))
        if end < len(text):
            # Prefer to cut at a paragraph, then a line, then a sentence, then a word,
            # looking only in the second half of the window so pieces don't get tiny.
            end = _best_break(text, start + size // 2, end)
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
        space = text.find(" ", start, end)
        if space != -1:
            start = space + 1  # begin the next piece at a word, not mid-word
    return [piece for piece in pieces if piece]


def _best_break(text: str, low: int, high: int) -> int:
    for separator in ("\n\n", "\n", ". ", " "):
        cut = text.rfind(separator, low, high)
        if cut != -1:
            return cut + len(separator)
    return high  # no break point at all (one giant word): hard cut


# ---------- The job (uses the database) ----------


def process_document(session: Session, document_id: uuid.UUID, embedder: Embedder) -> None:
    document = session.get(Document, document_id)
    if document is None:
        logger.info("document_gone", extra={"document_id": str(document_id)})
        return  # the student deleted it while it was queued: nothing to do

    file = session.get(DocumentFile, document_id)
    if file is None:
        if document.status == "ready":
            return  # already processed: this job ran twice, which is harmless
        raise PermanentJobError("the uploaded file is no longer available; please upload again")

    document.status = "processing"
    session.commit()  # lets the student see "processing" while the slow part runs

    pages = extract_pages(file.content)
    chunks = chunk_pages(pages)
    if not chunks:
        raise PermanentJobError("no text found in this PDF (scanned PDFs aren't supported yet)")
    vectors = embedder.embed_documents([chunk.text for chunk in chunks])

    # Idempotency: remove chunks from any earlier, interrupted attempt first.
    session.execute(delete(Chunk).where(Chunk.document_id == document_id))
    session.add_all(
        Chunk(
            user_id=document.user_id,
            course_id=document.course_id,
            document_id=document_id,
            page=chunk.page,
            position=chunk.position,
            text=chunk.text,
            embedding=vector,
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    )
    document.status = "ready"
    document.page_count = len(pages)
    document.error = None
    session.delete(file)  # D7: the original file isn't kept once processed

    # What happens next depends on the kind of document. The follow-up job is queued in
    # the SAME transaction, so it exists if and only if the chunks were saved.
    course = session.get_one(Course, document.course_id)
    if document.kind == "syllabus":
        start_extraction(session, course, document_id)
    elif document.kind == "notes" and course.syllabus_status in ("mapping", "confirmed"):
        start_mapping(session, course)  # new notes may cover more topics

    session.commit()  # chunks, status, file deletion and the next job are saved together
    logger.info(
        "document_processed",
        extra={"document_id": str(document_id), "pages": len(pages), "chunks": len(chunks)},
    )


def mark_document_failed(session: Session, document_id: uuid.UUID, message: str) -> None:
    """Called when its job gives up. The student sees `message` and can upload again."""
    document = session.get(Document, document_id)
    if document is None:
        return
    document.status = "failed"
    document.error = message[:500]
    session.execute(delete(DocumentFile).where(DocumentFile.document_id == document_id))
    session.commit()
    if document.kind == "syllabus":
        mark_syllabus_failed(session, document.course_id, message)
