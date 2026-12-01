"""Unit tests for MarkdownCardStore and Markdown serialization."""

from pathlib import Path
from uuid import uuid4

import pytest

from spaced_repetitions.domain.exceptions import StorageError
from spaced_repetitions.domain.models import CardContent
from spaced_repetitions.repository.markdown_store import (
    BACK_MARKER,
    FRONT_MARKER,
    MarkdownCardStore,
    build_card_relative_path,
    format_card_markdown,
    parse_card_markdown,
)


def test_format_and_parse_round_trip() -> None:
    """Markdown with horizontal rules and code blocks round-trips losslessly."""
    content = CardContent(
        front="# What is FSRS?\n\n---\nExplain briefly.",
        back="Free Spaced Repetition Scheduler.\n\n```python\nx = 1\n```",
    )

    serialized = format_card_markdown(content)
    parsed = parse_card_markdown(serialized)

    assert parsed == content


def test_format_and_parse_empty_sections() -> None:
    """Empty front and back strings still round-trip cleanly."""
    content = CardContent(front="", back="")
    assert parse_card_markdown(format_card_markdown(content)) == content


def test_parse_normalizes_crlf() -> None:
    """Windows CRLF line endings are parsed cleanly."""
    raw = f"{FRONT_MARKER}\r\nQuestion\r\n\r\n{BACK_MARKER}\r\nAnswer\r\n"
    assert parse_card_markdown(raw) == CardContent(
        front="Question",
        back="Answer",
    )


@pytest.mark.parametrize(
    "content",
    [
        CardContent(front=f"bad {FRONT_MARKER}", back="ok"),
        CardContent(front="ok", back=f"bad {BACK_MARKER}"),
    ],
)
def test_format_rejects_internal_markers(content: CardContent) -> None:
    """Embedding internal section markers is rejected."""
    with pytest.raises(StorageError):
        format_card_markdown(content)


@pytest.mark.parametrize(
    "raw_text",
    [
        "plain markdown without markers",
        f"{FRONT_MARKER}\nonly front section\n",
    ],
)
def test_parse_rejects_malformed_markdown(raw_text: str) -> None:
    """Missing front or back marker raises StorageError."""
    with pytest.raises(StorageError):
        parse_card_markdown(raw_text)


async def test_write_read_overwrite_and_delete(tmp_path: Path) -> None:
    """MarkdownCardStore persists, updates, and deletes card files."""
    store = MarkdownCardStore(tmp_path)
    await store.ensure_base_dir()
    rel_path = build_card_relative_path(uuid4(), uuid4())

    initial = CardContent(front="Q1", back="A1")
    await store.write(rel_path, initial)
    assert await store.read(rel_path) == initial

    updated = CardContent(front="Q1 updated", back="A1 updated")
    await store.write(rel_path, updated)
    assert await store.read(rel_path) == updated

    await store.delete(rel_path)
    assert not (tmp_path / rel_path).exists()
    assert not (tmp_path / rel_path).parent.exists()


async def test_delete_missing_file_is_idempotent(tmp_path: Path) -> None:
    """Deleting a non-existent file does not raise an error."""
    store = MarkdownCardStore(tmp_path)
    rel_path = build_card_relative_path(uuid4(), uuid4())
    await store.delete(rel_path)


async def test_read_missing_file_raises_storage_error(tmp_path: Path) -> None:
    """Reading a missing card file raises StorageError."""
    store = MarkdownCardStore(tmp_path)
    rel_path = build_card_relative_path(uuid4(), uuid4())
    with pytest.raises(StorageError):
        await store.read(rel_path)


@pytest.mark.parametrize(
    "bad_path",
    [
        "../outside.md",
        "deck/../../outside.md",
        "/etc/passwd",
        ".",
    ],
)
async def test_path_traversal_is_blocked(
    tmp_path: Path,
    bad_path: str,
) -> None:
    """Paths escaping the configured cards directory are rejected."""
    store = MarkdownCardStore(tmp_path)
    with pytest.raises(StorageError):
        await store.write(bad_path, CardContent(front="Q", back="A"))
    with pytest.raises(StorageError):
        await store.read(bad_path)
    with pytest.raises(StorageError):
        await store.delete(bad_path)
