"""Application service for spaced repetition reviews and history."""

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final
from uuid import UUID, uuid4

from spaced_repetitions.domain.card import Card, CardRecord
from spaced_repetitions.domain.exceptions import NotFoundError, ValidationError
from spaced_repetitions.domain.ports import (
    CardContentStorage,
    Scheduler,
    UnitOfWork,
    UnitOfWorkFactory,
)
from spaced_repetitions.domain.review import Rating, ReviewLog, ReviewOutcome
from spaced_repetitions.service.common import resolve_utc_now

MIN_DURATION_MS: Final[int] = 0


@dataclass(frozen=True, slots=True)
class ReviewSubmission:
    """Updated card record and audit log persisted after a review."""

    card: CardRecord
    review_log: ReviewLog


def _validate_duration(review_duration_ms: int | None) -> None:
    if review_duration_ms is not None and review_duration_ms < MIN_DURATION_MS:
        raise ValidationError("review_duration_ms must be non-negative")


def _build_review_log(
    existing: CardRecord,
    rating: Rating,
    outcome: ReviewOutcome,
    reviewed_at: datetime,
    review_duration_ms: int | None,
) -> ReviewLog:
    previous = existing.schedule
    return ReviewLog(
        id=uuid4(),
        card_id=existing.id,
        rating=rating,
        reviewed_at=reviewed_at,
        state_before=previous.state,
        stability_before=previous.stability,
        difficulty_before=previous.difficulty,
        scheduled_days=outcome.scheduled_days,
        review_duration_ms=review_duration_ms,
    )


async def _persist_review(
    uow: UnitOfWork,
    updated_record: CardRecord,
    review_log: ReviewLog,
) -> ReviewSubmission:
    persisted_card = await uow.cards.update(updated_record)
    if persisted_card is None:
        raise NotFoundError(f"Card {updated_record.id} not found")
    persisted_log = await uow.reviews.create(review_log)
    return ReviewSubmission(
        card=persisted_card,
        review_log=persisted_log,
    )


class ReviewService:
    """Coordinates due-card selection, FSRS rescheduling, and review logs."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        storage: CardContentStorage,
        scheduler: Scheduler,
    ) -> None:
        """Store unit-of-work factory, Markdown store, and FSRS scheduler."""
        self._uow_factory = uow_factory
        self._storage = storage
        self._scheduler = scheduler

    async def get_next_card(
        self,
        deck_id: UUID,
        *,
        now: datetime | None = None,
    ) -> Card | None:
        """Return the earliest due card in a deck with its Markdown sides."""
        timestamp = resolve_utc_now(now)
        async with self._uow_factory.begin() as uow:
            deck = await uow.decks.get_by_id(deck_id)
            if deck is None:
                raise NotFoundError(f"Deck {deck_id} not found")
            due_record = await uow.cards.get_next_due(deck_id, timestamp)

        if due_record is None:
            return None
        sides = await self._storage.read(due_record.file_path)
        return Card(record=due_record, sides=sides)

    async def review_card(
        self,
        card_id: UUID,
        rating: Rating,
        *,
        review_duration_ms: int | None = None,
        now: datetime | None = None,
    ) -> ReviewSubmission:
        """Reschedule a card via FSRS and save card + review log atomically."""
        _validate_duration(review_duration_ms)
        timestamp = resolve_utc_now(now)

        async with self._uow_factory.begin() as uow:
            existing = await uow.cards.get_by_id(card_id)
            if existing is None:
                raise NotFoundError(f"Card {card_id} not found")
            outcome = self._scheduler.review(
                existing.schedule,
                rating,
                timestamp,
            )
            return await _persist_review(
                uow,
                replace(
                    existing,
                    schedule=outcome.schedule,
                    updated_at=timestamp,
                ),
                _build_review_log(
                    existing,
                    rating,
                    outcome,
                    timestamp,
                    review_duration_ms,
                ),
            )

    async def get_review_history(self, card_id: UUID) -> list[ReviewLog]:
        """Return all review logs for an existing card, newest first."""
        async with self._uow_factory.begin() as uow:
            existing = await uow.cards.get_by_id(card_id)
            if existing is None:
                raise NotFoundError(f"Card {card_id} not found")
            return await uow.reviews.list_by_card(card_id)
