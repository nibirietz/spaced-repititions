"""Shared validation and storage helpers for the service layer."""

from collections.abc import Iterable
from datetime import UTC, datetime

from spaced_repetitions.domain.card import CardContent
from spaced_repetitions.domain.exceptions import StorageError, ValidationError
from spaced_repetitions.domain.ports import CardContentStorage


def resolve_utc_now(now: datetime | None) -> datetime:
    """Return a UTC-normalized timestamp, defaulting to current UTC time."""
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValidationError("now must be timezone-aware")
    return now.astimezone(UTC)


def validate_non_empty_text(raw_text: str, field_name: str) -> str:
    """Strip whitespace and ensure a required text field is not blank."""
    cleaned = raw_text.strip()
    if not cleaned:
        raise ValidationError(f"{field_name} cannot be empty")
    return cleaned


def normalize_tags(raw_tags: Iterable[str]) -> tuple[str, ...]:
    """Trim, validate, and deduplicate tags while preserving order."""
    seen: set[str] = set()
    normalized: list[str] = []
    for raw_tag in raw_tags:
        cleaned = validate_non_empty_text(raw_tag, "Tag")
        if cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)
    return tuple(normalized)


async def best_effort_delete(
    storage: CardContentStorage,
    relative_path: str,
) -> None:
    """Delete a Markdown file without masking an earlier error."""
    try:
        await storage.delete(relative_path)
    except StorageError:
        return


async def best_effort_restore(
    storage: CardContentStorage,
    relative_path: str,
    backup_sides: CardContent,
) -> None:
    """Restore a Markdown file from backup without masking an earlier error."""
    try:
        await storage.write(relative_path, backup_sides)
    except StorageError:
        return
