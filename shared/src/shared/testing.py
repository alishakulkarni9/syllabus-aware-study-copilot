"""Helpers for tests in every package (kept here so all test folders can import them)."""

import hashlib
import uuid

from sqlalchemy.orm import Session

from shared.llm import Message, ProviderError
from shared.models import EMBEDDING_DIM, Course, Document, DocumentFile, User


def create_course(session: Session) -> Course:
    """A fresh user with one course (a new user each time keeps tests isolated)."""
    user = User(email=f"test-{uuid.uuid4()}@example.com")
    session.add(user)
    session.flush()
    course = Course(user_id=user.id, name="Test course")
    session.add(course)
    session.commit()
    return course


def create_document(
    session: Session, pdf_bytes: bytes, course: Course | None = None, kind: str = "notes"
) -> Document:
    """A queued document with its file, as an upload would create (new course if none given)."""
    if course is None:
        course = create_course(session)
    document = Document(
        user_id=course.user_id,
        course_id=course.id,
        kind=kind,
        filename="notes.pdf",
        mime_type="application/pdf",
        sha256=hashlib.sha256(pdf_bytes).hexdigest(),
        status="queued",
    )
    session.add(document)
    session.flush()
    session.add(DocumentFile(document_id=document.id, content=pdf_bytes))
    session.commit()
    return document


def make_pdf(pages: list[str]) -> bytes:
    """Build a small, valid PDF with one line of text per page (no PDF library needed).

    A PDF is a set of numbered objects (catalog → page list → pages → content
    streams) plus a cross-reference table ("xref") giving each object's byte offset.
    """
    page_ids = [4 + 2 * i for i in range(len(pages))]
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: (
            f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] "
            f"/Count {len(pages)} >>"
        ).encode(),
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    for page_id, text in zip(page_ids, pages, strict=True):
        content_id = page_id + 1
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode()
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode()
        objects[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode() + objects[number] + b"\nendobj\n"
    xref_at = len(out)
    size = max(objects) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
    for number in range(1, size):
        out += f"{offsets[number]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    return bytes(out)


class FakeEmbedder:
    """Stands in for the real model in tests: instant, no download, right vector size."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] * EMBEDDING_DIM for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0] * EMBEDDING_DIM


class FakeProvider:
    """An LLM provider that returns a fixed reply, or raises a fixed error. Records calls."""

    def __init__(
        self, name: str, reply: str = "fake answer [1]", error: ProviderError | None = None
    ) -> None:
        self.name = name
        self._reply = reply
        self._error = error
        self.calls: list[list[Message]] = []
        self.json_mode_calls: list[bool] = []

    def complete(self, messages: list[Message], json_mode: bool = False) -> str:
        self.calls.append(messages)
        self.json_mode_calls.append(json_mode)
        if self._error is not None:
            raise self._error
        return self._reply
