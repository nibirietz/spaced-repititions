"""Pydantic v2 request and response schemas for deck endpoints."""

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from spaced_repetitions.domain.deck import Deck, DeckStats


class DeckCreateRequest(BaseModel):
    """Payload for creating a new deck."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str = ""


class DeckUpdateRequest(BaseModel):
    """Partial update payload for a deck."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None


class DeckResponse(BaseModel):
    """Serialized deck entity."""

    id: UUID
    name: str
    description: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, deck: Deck) -> Self:
        """Build a response DTO from a domain ``Deck``."""
        return cls(
            id=deck.id,
            name=deck.name,
            description=deck.description,
            created_at=deck.created_at,
            updated_at=deck.updated_at,
        )


class DeckStatsResponse(DeckResponse):
    """Deck entity augmented with total and currently due card counts."""

    total_cards: int
    due_cards: int

    @classmethod
    def from_stats(cls, stats: DeckStats) -> Self:
        """Build a response DTO from a domain ``DeckStats``."""
        deck = stats.deck
        return cls(
            id=deck.id,
            name=deck.name,
            description=deck.description,
            created_at=deck.created_at,
            updated_at=deck.updated_at,
            total_cards=stats.total_cards,
            due_cards=stats.due_cards,
        )
