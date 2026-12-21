import pytest

from shared.db import sqlalchemy_url


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgresql://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db"),  # older style
        ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),  # unchanged
    ],
)
def test_sqlalchemy_url_names_the_driver(given: str, expected: str):
    assert sqlalchemy_url(given) == expected
