"""Card domain entities and scheduling value objects."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class CardState(StrEnum):
    """FSRS learning state of a card."""

    LEARNING = "learning"
    REVIEW = "review"
    RELEARNING = "relearning"


@dataclass(frozen=True, slots=True)
class CardContent:
    """Markdown front and back sides stored on disk."""

    front: str
    back: str


@dataclass(frozen=True, slots=True)
class CardSchedule:
    """FSRS scheduling parameters persisted in PostgreSQL."""

    state: CardState
    step: int | None
    stability: float | None
    difficulty: float | None
    due_at: datetime
    last_review_at: datetime | None
    reps: int = 0
    lapses: int = 0


@dataclass(frozen=True, slots=True)
class CardRecord:
    """Card metadata and FSRS schedule stored in PostgreSQL."""

    id: UUID
    deck_id: UUID
    name: str
    file_path: str
    tags: tuple[str, ...]
    schedule: CardSchedule
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class Card:
    """Full card combining PostgreSQL metadata and Markdown content."""

    record: CardRecord
    sides: CardContent


@dataclass(frozen=True, slots=True)
class CardFilter:
    """Optional query parameters for listing cards."""

    name: str | None = None
    deck_id: UUID | None = None
    deck_name: str | None = None
    tag: str | None = None


def build_card_relative_path(deck_id: UUID, card_id: UUID) -> str:
    """Build deterministic relative path for a card Markdown file."""
    return f"{deck_id}/{card_id}.md"
