"""Filesystem storage for Markdown card files."""

import asyncio
import os
import tempfile
from pathlib import Path
from typing import Final

from spaced_repetitions.domain.exceptions import StorageError
from spaced_repetitions.domain.models import CardContent
from spaced_repetitions.repository.markdown_codec import (
    BACK_MARKER as BACK_MARKER,
)
from spaced_repetitions.repository.markdown_codec import (
    FRONT_MARKER as FRONT_MARKER,
)
from spaced_repetitions.repository.markdown_codec import (
    build_card_relative_path as build_card_relative_path,
)
from spaced_repetitions.repository.markdown_codec import (
    format_card_markdown as format_card_markdown,
)
from spaced_repetitions.repository.markdown_codec import (
    parse_card_markdown as parse_card_markdown,
)

FILE_ENCODING: Final[str] = "utf-8"


def _resolve_card_path(base_dir: Path, relative_path: str) -> Path:
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / relative_path).resolve()
    if candidate == base_resolved or not candidate.is_relative_to(
        base_resolved,
    ):
        raise StorageError(
            f"Invalid card path outside base directory: {relative_path}",
        )
    return candidate


def _create_temp_file(parent_dir: Path, serialized: str) -> Path:
    parent_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding=FILE_ENCODING,
        dir=parent_dir,
        suffix=".tmp",
        delete=False,
    ) as tmp_file:
        tmp_file.write(serialized)
        tmp_file.flush()
        os.fsync(tmp_file.fileno())
        return Path(tmp_file.name)


def _write_temp_and_replace(target: Path, serialized: str) -> None:
    tmp_path = _create_temp_file(target.parent, serialized)
    try:
        os.replace(tmp_path, target)
    except OSError:
        tmp_path.unlink(missing_ok=True)
        raise


def _read_card_file(base_dir: Path, relative_path: str) -> CardContent:
    target = _resolve_card_path(base_dir, relative_path)
    try:
        raw_text = target.read_text(encoding=FILE_ENCODING)
    except OSError as exc:
        raise StorageError(f"Failed to read card file {relative_path}") from exc
    return parse_card_markdown(raw_text)


def _write_card_file(
    base_dir: Path,
    relative_path: str,
    card_content: CardContent,
) -> None:
    target = _resolve_card_path(base_dir, relative_path)
    serialized = format_card_markdown(card_content)
    try:
        _write_temp_and_replace(target, serialized)
    except OSError as exc:
        raise StorageError(
            f"Failed to write card file {relative_path}",
        ) from exc


def _delete_card_file(base_dir: Path, relative_path: str) -> None:
    target = _resolve_card_path(base_dir, relative_path)
    base_resolved = base_dir.resolve()
    try:
        target.unlink(missing_ok=True)
    except OSError as exc:
        raise StorageError(
            f"Failed to delete card file {relative_path}",
        ) from exc
    parent = target.parent
    if parent != base_resolved and parent.is_relative_to(base_resolved):
        try:
            parent.rmdir()
        except OSError:
            return


class MarkdownCardStore:
    """Async local filesystem store for card ``.md`` files."""

    def __init__(self, base_dir: Path) -> None:
        """Store cards relative to ``base_dir``."""
        self._base_dir = base_dir

    async def ensure_base_dir(self) -> None:
        """Create the cards root directory if it does not exist."""
        await asyncio.to_thread(
            self._base_dir.mkdir,
            parents=True,
            exist_ok=True,
        )

    async def read(self, relative_path: str) -> CardContent:
        """Read and parse a card Markdown file."""
        return await asyncio.to_thread(
            _read_card_file,
            self._base_dir,
            relative_path,
        )

    async def write(
        self,
        relative_path: str,
        card_content: CardContent,
    ) -> None:
        """Atomically write card content to a Markdown file."""
        await asyncio.to_thread(
            _write_card_file,
            self._base_dir,
            relative_path,
            card_content,
        )

    async def delete(self, relative_path: str) -> None:
        """Delete a card Markdown file if present and prune empty deck dir."""
        await asyncio.to_thread(
            _delete_card_file,
            self._base_dir,
            relative_path,
        )
