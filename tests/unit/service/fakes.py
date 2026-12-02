"""In-memory fakes implementing domain ports for service unit tests."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from uuid import UUID

from spaced_repetitions.domain.card import (
    CardContent,
    CardFilter,
    CardRecord,
    CardState,
)
from spaced_repetitions.domain.deck import Deck, DeckStats
from spaced_repetitions.domain.exceptions import (
    ConflictError,
    NotFoundError,
    StorageError,
)
from spaced_repetitions.domain.review import Rating, ReviewLog
from spaced_repetitions.domain.stats import (
    CardMaturityBreakdown,
    CardStatsSnapshot,
    RatingBreakdown,
    ReviewPeriodStats,
)


@dataclass
class InMemoryStoreState:
    """Mutable in-memory database state with optional fault injection."""

    decks: dict[UUID, Deck] = field(default_factory=dict)
    cards: dict[UUID, CardRecord] = field(default_factory=dict)
    reviews: list[ReviewLog] = field(default_factory=list)
    card_create_error: Exception | None = None
    card_update_error: Exception | None = None
    review_create_error: Exception | None = None


class InMemoryCardStorage:
    """In-memory implementation of ``CardContentStorage``."""

    def __init__(self) -> None:
        """Initialize an empty virtual Markdown file tree."""
        self.files: dict[str, CardContent] = {}
        self.write_error: Exception | None = None

    async def ensure_base_dir(self) -> None:
        """No-op for in-memory storage."""

    async def read(self, relative_path: str) -> CardContent:
        """Return stored card sides or raise ``StorageError``."""
        if relative_path not in self.files:
            raise StorageError(f"Card file not found: {relative_path}")
        return self.files[relative_path]

    async def write(
        self,
        relative_path: str,
        card_content: CardContent,
    ) -> None:
        """Store card sides in memory."""
        if self.write_error is not None:
            raise self.write_error
        self.files[relative_path] = card_content

    async def delete(self, relative_path: str) -> None:
        """Idempotently remove a stored card file."""
        self.files.pop(relative_path, None)


class InMemoryDeckRepository:
    """In-memory implementation of ``DeckRepository``."""

    def __init__(self, state: InMemoryStoreState) -> None:
        """Bind repository to shared in-memory state."""
        self._state = state

    async def create(self, deck: Deck) -> Deck:
        """Insert a deck while enforcing unique deck names."""
        if any(existing.name == deck.name for existing in self._state.decks.values()):
            raise ConflictError(f"Deck with name '{deck.name}' already exists")
        self._state.decks[deck.id] = deck
        return deck

    async def get_by_id(self, deck_id: UUID) -> Deck | None:
        """Fetch a deck by ID."""
        return self._state.decks.get(deck_id)

    async def get_by_name(self, name: str) -> Deck | None:
        """Fetch a deck by name."""
        for deck in self._state.decks.values():
            if deck.name == name:
                return deck
        return None

    async def list_with_stats(self, now: datetime) -> list[DeckStats]:
        """List all decks ordered by creation time with total and due counts."""
        ordered_decks = sorted(
            self._state.decks.values(),
            key=lambda deck: (deck.created_at, deck.id),
        )
        stats: list[DeckStats] = []
        for deck in ordered_decks:
            deck_cards = [
                card
                for card in self._state.cards.values()
                if card.deck_id == deck.id
            ]
            due_count = sum(
                1 for card in deck_cards if card.schedule.due_at <= now
            )
            stats.append(
                DeckStats(
                    deck=deck,
                    total_cards=len(deck_cards),
                    due_cards=due_count,
                ),
            )
        return stats

    async def update(
        self,
        deck_id: UUID,
        name: str,
        description: str,
        updated_at: datetime,
    ) -> Deck | None:
        """Update deck fields while enforcing unique names."""
        existing = self._state.decks.get(deck_id)
        if existing is None:
            return None
        for other_id, other in self._state.decks.items():
            if other_id != deck_id and other.name == name:
                raise ConflictError(f"Deck with name '{name}' already exists")
        updated = replace(
            existing,
            name=name,
            description=description,
            updated_at=updated_at,
        )
        self._state.decks[deck_id] = updated
        return updated

    async def delete(self, deck_id: UUID) -> bool:
        """Delete a deck and cascade to its cards and review logs."""
        removed = self._state.decks.pop(deck_id, None)
        if removed is None:
            return False
        removed_card_ids = {
            card_id
            for card_id, card in self._state.cards.items()
            if card.deck_id == deck_id
        }
        for card_id in removed_card_ids:
            self._state.cards.pop(card_id, None)
        self._state.reviews = [
            log
            for log in self._state.reviews
            if log.card_id not in removed_card_ids
        ]
        return True


class InMemoryCardRepository:
    """In-memory implementation of ``CardRepository``."""

    def __init__(self, state: InMemoryStoreState) -> None:
        """Bind repository to shared in-memory state."""
        self._state = state

    async def create(self, record: CardRecord) -> CardRecord:
        """Insert a card while enforcing FK to deck and unique file_path."""
        if self._state.card_create_error is not None:
            raise self._state.card_create_error
        if record.deck_id not in self._state.decks:
            raise NotFoundError(f"Deck {record.deck_id} not found")
        if any(
            existing.file_path == record.file_path
            for existing in self._state.cards.values()
        ):
            raise ConflictError(
                f"Card with file_path '{record.file_path}' already exists",
            )
        self._state.cards[record.id] = record
        return record

    async def get_by_id(self, card_id: UUID) -> CardRecord | None:
        """Fetch a card record by ID."""
        return self._state.cards.get(card_id)

    async def list_by_filter(
        self,
        card_filter: CardFilter,
    ) -> list[CardRecord]:
        """Filter cards using the same semantics as PostgreSQL."""
        matched: list[CardRecord] = []
        for card in self._state.cards.values():
            if card_filter.deck_id is not None and card.deck_id != card_filter.deck_id:
                continue
            if card_filter.deck_name is not None:
                deck = self._state.decks.get(card.deck_id)
                if deck is None or deck.name != card_filter.deck_name:
                    continue
            if (
                card_filter.name is not None
                and card_filter.name.lower() not in card.name.lower()
            ):
                continue
            if card_filter.tag is not None and card_filter.tag not in card.tags:
                continue
            matched.append(card)
        return sorted(matched, key=lambda card: (card.created_at, card.id))

    async def get_next_due(
        self,
        deck_id: UUID,
        now: datetime,
    ) -> CardRecord | None:
        """Return the earliest due card in ``deck_id`` as of ``now``."""
        due_cards = [
            card
            for card in self._state.cards.values()
            if card.deck_id == deck_id and card.schedule.due_at <= now
        ]
        if not due_cards:
            return None
        return min(
            due_cards,
            key=lambda card: (card.schedule.due_at, card.created_at),
        )

    async def update(self, record: CardRecord) -> CardRecord | None:
        """Update an existing card while enforcing FK and unique file_path."""
        if self._state.card_update_error is not None:
            raise self._state.card_update_error
        if record.id not in self._state.cards:
            return None
        if record.deck_id not in self._state.decks:
            raise NotFoundError(f"Deck {record.deck_id} not found")
        for other_id, other in self._state.cards.items():
            if other_id != record.id and other.file_path == record.file_path:
                raise ConflictError(
                    f"Card with file_path '{record.file_path}' already exists",
                )
        self._state.cards[record.id] = record
        return record

    async def delete(self, card_id: UUID) -> CardRecord | None:
        """Delete a card and cascade to its review logs."""
        removed = self._state.cards.pop(card_id, None)
        if removed is None:
            return None
        self._state.reviews = [
            log for log in self._state.reviews if log.card_id != card_id
        ]
        return removed


class InMemoryReviewLogRepository:
    """In-memory implementation of ``ReviewLogRepository``."""

    def __init__(self, state: InMemoryStoreState) -> None:
        """Bind repository to shared in-memory state."""
        self._state = state

    async def create(self, review_log: ReviewLog) -> ReviewLog:
        """Append a review log entry while enforcing FK to card."""
        if self._state.review_create_error is not None:
            raise self._state.review_create_error
        if review_log.card_id not in self._state.cards:
            raise NotFoundError(f"Card {review_log.card_id} not found")
        self._state.reviews.append(review_log)
        return review_log

    async def list_by_card(self, card_id: UUID) -> list[ReviewLog]:
        """Return review logs for a card ordered newest first."""
        card_logs = [
            log for log in self._state.reviews if log.card_id == card_id
        ]
        return sorted(
            card_logs,
            key=lambda log: (log.reviewed_at, log.id),
            reverse=True,
        )


class InMemoryStatsRepository:
    """In-memory implementation of ``StatsRepository``."""

    def __init__(self, state: InMemoryStoreState) -> None:
        """Bind repository to shared in-memory state."""
        self._state = state

    def _filtered_cards(self, deck_id: UUID | None) -> list[CardRecord]:
        return [
            card
            for card in self._state.cards.values()
            if deck_id is None or card.deck_id == deck_id
        ]

    def _filtered_reviews(self, deck_id: UUID | None) -> list[ReviewLog]:
        if deck_id is None:
            return list(self._state.reviews)
        card_ids = {card.id for card in self._filtered_cards(deck_id)}
        return [
            log for log in self._state.reviews if log.card_id in card_ids
        ]

    async def get_card_snapshot(
        self,
        deck_id: UUID | None,
        now: datetime,
    ) -> CardStatsSnapshot:
        """Compute card maturity and due counts in memory."""
        cards = self._filtered_cards(deck_id)
        maturity = CardMaturityBreakdown(
            new=sum(1 for c in cards if c.schedule.reps == 0),
            learning=sum(
                1
                for c in cards
                if c.schedule.state is CardState.LEARNING
                and c.schedule.reps > 0
            ),
            young=sum(
                1
                for c in cards
                if c.schedule.state is CardState.REVIEW
                and (c.schedule.stability or 0.0) < 21.0
            ),
            mature=sum(
                1
                for c in cards
                if c.schedule.state is CardState.REVIEW
                and (c.schedule.stability or 0.0) >= 21.0
            ),
            relearning=sum(
                1 for c in cards if c.schedule.state is CardState.RELEARNING
            ),
        )
        return CardStatsSnapshot(
            total_cards=len(cards),
            due_now=sum(1 for c in cards if c.schedule.due_at <= now),
            maturity=maturity,
        )

    async def get_forecast_counts(
        self,
        deck_id: UUID | None,
        today: date,
        end_exclusive: datetime,
    ) -> dict[date, int]:
        """Count due cards per UTC day, clamping overdue cards to ``today``."""
        counts: dict[date, int] = {}
        for card in self._filtered_cards(deck_id):
            if card.schedule.due_at < end_exclusive:
                due_day = max(card.schedule.due_at.astimezone(UTC).date(), today)
                counts[due_day] = counts.get(due_day, 0) + 1
        return counts

    async def get_review_period_stats(
        self,
        deck_id: UUID | None,
        since: datetime,
        until: datetime,
    ) -> ReviewPeriodStats:
        """Aggregate review logs within ``[since, until]``."""
        logs = [
            log
            for log in self._filtered_reviews(deck_id)
            if since <= log.reviewed_at <= until
        ]
        daily_counts: dict[date, int] = {}
        for log in logs:
            day = log.reviewed_at.astimezone(UTC).date()
            daily_counts[day] = daily_counts.get(day, 0) + 1

        durations = [
            log.review_duration_ms
            for log in logs
            if log.review_duration_ms is not None
        ]
        avg_duration = (
            round(sum(durations) / len(durations)) if durations else None
        )
        review_logs = [
            log for log in logs if log.state_before is CardState.REVIEW
        ]
        return ReviewPeriodStats(
            daily_counts=daily_counts,
            ratings=RatingBreakdown(
                again=sum(1 for log in logs if log.rating is Rating.AGAIN),
                hard=sum(1 for log in logs if log.rating is Rating.HARD),
                good=sum(1 for log in logs if log.rating is Rating.GOOD),
                easy=sum(1 for log in logs if log.rating is Rating.EASY),
            ),
            review_state_total=len(review_logs),
            review_state_passed=sum(
                1 for log in review_logs if log.rating is not Rating.AGAIN
            ),
            average_duration_ms=avg_duration,
        )

    async def get_active_review_days(
        self,
        deck_id: UUID | None,
        until: datetime,
    ) -> list[date]:
        """Return distinct UTC review days up to ``until``, newest first."""
        days = {
            log.reviewed_at.astimezone(UTC).date()
            for log in self._filtered_reviews(deck_id)
            if log.reviewed_at <= until
        }
        return sorted(days, reverse=True)


class FakeUnitOfWork:
    """Transactional bundle of in-memory repositories."""

    def __init__(self, state: InMemoryStoreState) -> None:
        """Bind repositories to a shared in-memory state."""
        self.decks = InMemoryDeckRepository(state)
        self.cards = InMemoryCardRepository(state)
        self.reviews = InMemoryReviewLogRepository(state)
        self.stats = InMemoryStatsRepository(state)


class FakeUnitOfWorkFactory:
    """Factory opening transactional ``FakeUnitOfWork`` scopes with rollback."""

    def __init__(self, state: InMemoryStoreState | None = None) -> None:
        """Create a factory over an existing or fresh ``InMemoryStoreState``."""
        self.state = InMemoryStoreState() if state is None else state

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[FakeUnitOfWork]:
        """Snapshot state before the transaction and roll back on exception."""
        decks_snapshot = dict(self.state.decks)
        cards_snapshot = dict(self.state.cards)
        reviews_snapshot = list(self.state.reviews)
        try:
            yield FakeUnitOfWork(self.state)
        except Exception:
            self.state.decks = decks_snapshot
            self.state.cards = cards_snapshot
            self.state.reviews = reviews_snapshot
            raise
