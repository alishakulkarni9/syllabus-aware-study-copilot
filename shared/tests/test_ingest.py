import pytest

from shared.ingest import chunk_pages, clean_text, extract_pages, split_text
from shared.jobs import PermanentJobError
from shared.testing import make_pdf


def test_extract_pages_reads_text_per_page():
    pages = extract_pages(make_pdf(["Deadlocks need four conditions.", "Paging uses frames."]))
    assert pages == ["Deadlocks need four conditions.", "Paging uses frames."]


def test_unreadable_pdf_is_a_permanent_error():
    with pytest.raises(PermanentJobError):
        extract_pages(b"%PDF-1.4\nthis is not really a pdf")


def test_clean_text_removes_nul_and_extra_whitespace():
    assert clean_text("a\x00b   c\r\n\n\n\nd  ") == "ab c\n\nd"


def test_short_text_is_one_piece():
    assert split_text("A short page.", size=100, overlap=10) == ["A short page."]


def test_long_text_is_split_with_overlap_at_word_boundaries():
    words = [f"word{i}" for i in range(400)]
    text = " ".join(words)  # ~3,500 characters

    pieces = split_text(text, size=1000, overlap=100)

    assert len(pieces) > 3
    assert all(len(piece) <= 1000 for piece in pieces)
    # No word is cut in half: every piece starts and ends with a complete word.
    assert all(piece.split()[0] in words and piece.split()[-1] in words for piece in pieces)
    # Overlap: each piece starts with words that ended the previous one.
    assert all(pieces[i + 1].split()[0] in pieces[i] for i in range(len(pieces) - 1))
    # Nothing is lost: every word appears in some piece.
    assert set(words) <= {w for piece in pieces for w in piece.split()}


def test_split_prefers_paragraph_breaks():
    text = "a" * 600 + "\n\n" + "b" * 600
    assert split_text(text, size=1000, overlap=50)[0] == "a" * 600


def test_chunks_keep_page_numbers_and_global_positions():
    chunks = chunk_pages(["page one", "", "page three"])
    assert [(c.page, c.position, c.text) for c in chunks] == [
        (1, 0, "page one"),
        (3, 1, "page three"),
    ]
