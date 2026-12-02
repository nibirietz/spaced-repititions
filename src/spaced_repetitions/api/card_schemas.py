"""Pydantic v2 request and response schemas for card endpoints."""

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from spaced_repetitions.domain.card import (
    Card,
    CardRecord,
    CardSchedule,
    CardState,
)


class CardScheduleResponse(BaseModel):
    """Serialized FSRS scheduling parameters of a card."""

    state: CardState
    step: int | None
    stability: float | None
    difficulty: float | None
    due_at: datetime
    last_review_at: datetime | None
    reps: int
    lapses: int

    @classmethod
    def from_domain(cls, schedule: CardSchedule) -> Self:
        """Build a response DTO from a domain ``CardSchedule``."""
        return cls(
            state=schedule.state,
            step=schedule.step,
            stability=schedule.stability,
            difficulty=schedule.difficulty,
            due_at=schedule.due_at,
            last_review_at=schedule.last_review_at,
            reps=schedule.reps,
            lapses=schedule.lapses,
        )


class CardCreateRequest(BaseModel):
    """Payload for creating a flashcard."""

    model_config = ConfigDict(extra="forbid")

    deck_id: UUID
    name: str
    front: str
    back: str
    tags: list[str] = Field(default_factory=list)


class CardUpdateRequest(BaseModel):
    """Partial update payload for a flashcard."""

    model_config = ConfigDict(extra="forbid")

    deck_id: UUID | None = None
    name: str | None = None
    front: str | None = None
    back: str | None = None
    tags: list[str] | None = None


class CardSummaryResponse(BaseModel):
    """Serialized card metadata and schedule without Markdown body."""

    id: UUID
    deck_id: UUID
    name: str
    file_path: str
    tags: list[str]
    schedule: CardScheduleResponse
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: CardRecord) -> Self:
        """Build a summary DTO from a domain ``CardRecord``."""
        return cls(
            id=record.id,
            deck_id=record.deck_id,
            name=record.name,
            file_path=record.file_path,
            tags=list(record.tags),
            schedule=CardScheduleResponse.from_domain(record.schedule),
            created_at=record.created_at,
            updated_at=record.updated_at,
        )


class CardDetailResponse(CardSummaryResponse):
    """Full card response including Markdown front and back sides."""

    front: str
    back: str

    @classmethod
    def from_card(cls, card: Card) -> Self:
        """Build a detailed DTO from a domain ``Card``."""
        record = card.record
        return cls(
            id=record.id,
            deck_id=record.deck_id,
            name=record.name,
            file_path=record.file_path,
            tags=list(record.tags),
            schedule=CardScheduleResponse.from_domain(record.schedule),
            created_at=record.created_at,
            updated_at=record.updated_at,
            front=card.sides.front,
            back=card.sides.back,
        )
