"""Deck domain entities."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Deck:
    """A deck grouping spaced repetition cards."""

    id: UUID
    name: str
    description: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class DeckStats:
    """Deck paired with card counts for overview endpoints."""

    deck: Deck
    total_cards: int
    due_cards: int
