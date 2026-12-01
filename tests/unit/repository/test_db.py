"""Unit tests for database helper utilities."""

from spaced_repetitions.repository.db import to_yoyo_dsn


def test_to_yoyo_dsn_converts_plain_postgresql() -> None:
    """Standard postgresql:// URIs are converted to postgresql+psycopg://."""
    plain = "postgresql://user:pass@localhost:5432/db"
    assert to_yoyo_dsn(plain) == "postgresql+psycopg://user:pass@localhost:5432/db"


def test_to_yoyo_dsn_preserves_psycopg_uri() -> None:
    """URIs already targeting psycopg are returned unchanged."""
    psycopg_uri = "postgresql+psycopg://user:pass@localhost:5432/db"
    assert to_yoyo_dsn(psycopg_uri) == psycopg_uri
