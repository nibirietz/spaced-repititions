"""Canonical Markdown serialization and parsing for flashcards."""

from typing import Final
from uuid import UUID

from spaced_repetitions.domain.exceptions import StorageError
from spaced_repetitions.domain.models import CardContent

FRONT_MARKER: Final[str] = "<!-- card:front -->"
BACK_MARKER: Final[str] = "<!-- card:back -->"
FRONT_PREFIX: Final[str] = f"{FRONT_MARKER}\n"
BACK_SEPARATOR: Final[str] = f"\n\n{BACK_MARKER}\n"


def build_card_relative_path(deck_id: UUID, card_id: UUID) -> str:
    """Build deterministic relative path for a card Markdown file."""
    return f"{deck_id}/{card_id}.md"


def format_card_markdown(card_content: CardContent) -> str:
    """Serialize ``CardContent`` into the canonical Markdown format."""
    for section in (card_content.front, card_content.back):
        if FRONT_MARKER in section or BACK_MARKER in section:
            raise StorageError(
                "Card content cannot contain internal section markers",
            )
    return (
        f"{FRONT_PREFIX}{card_content.front}"
        f"{BACK_SEPARATOR}{card_content.back}\n"
    )


def parse_card_markdown(raw_text: str) -> CardContent:
    """Parse canonical Markdown text into ``CardContent``."""
    normalized = raw_text.replace("\r\n", "\n")
    if not normalized.startswith(FRONT_PREFIX):
        raise StorageError("Card Markdown is missing front section marker")

    body = normalized.removeprefix(FRONT_PREFIX)
    parts = body.split(BACK_SEPARATOR, maxsplit=1)
    if len(parts) != 2:
        raise StorageError("Card Markdown is missing back section marker")

    front_part, back_part = parts
    return CardContent(
        front=front_part,
        back=back_part.removesuffix("\n"),
    )
