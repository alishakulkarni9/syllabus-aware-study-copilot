"""Upload checks (pure functions, so they're easy to test).

Limits come from DESIGN.md §3. The page limit (300) is checked by the worker,
because counting pages means parsing the PDF, which is too slow for a request.
"""

import hashlib

MAX_FILES_PER_UPLOAD = 5
MAX_FILE_BYTES = 25 * 1024 * 1024  # 25 MB
PDF_MAGIC = b"%PDF-"


class UploadRejected(ValueError):
    """A file failed validation. The message is safe to show the student."""


def check_pdf(filename: str, content: bytes) -> str:
    """Validate an uploaded PDF and return its SHA-256 hash (used to detect duplicates)."""
    if not content:
        raise UploadRejected(f"{filename}: the file is empty")
    if len(content) > MAX_FILE_BYTES:
        raise UploadRejected(f"{filename}: larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
    # Check the file's first bytes, not its name or the browser's Content-Type:
    # both are chosen by the client and can say anything.
    if not content.startswith(PDF_MAGIC):
        raise UploadRejected(f"{filename}: not a PDF file")
    return hashlib.sha256(content).hexdigest()


def safe_filename(name: str | None) -> str:
    """Keep only the base name (no folders) and cap the length."""
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    return base[:255] or "upload.pdf"
