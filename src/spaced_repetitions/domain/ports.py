"""Domain port interfaces (Protocols) for repositories, storage, and FSRS."""

from contextlib import AbstractAsyncContextManager
from datetime import datetime
from typing import Protocol
from uuid import UUID

from spaced_repetitions.domain.card import (
    CardContent,
    CardFilter,
    CardRecord,
    CardSchedule,
)
from spaced_repetitions.domain.deck import Deck, DeckStats
from spaced_repetitions.domain.review import Rating, ReviewLog, ReviewOutcome
from spaced_repetitions.domain.stats import StatsRepository as StatsRepository


class DeckRepository(Protocol):
    """Persistence contract for deck entities."""

    async def create(self, deck: Deck) -> Deck:
        """Persist a new deck."""

    async def get_by_id(self, deck_id: UUID) -> Deck | None:
        """Fetch a deck by its primary key."""

    async def get_by_name(self, name: str) -> Deck | None:
        """Fetch a deck by its unique name."""

    async def list_with_stats(self, now: datetime) -> list[DeckStats]:
        """List all decks together with total and due card counts."""

    async def update(
        self,
        deck_id: UUID,
        name: str,
        description: str,
        updated_at: datetime,
    ) -> Deck | None:
        """Update deck metadata and return the updated record."""

    async def delete(self, deck_id: UUID) -> bool:
        """Delete a deck by ID and report whether it existed."""


class CardRepository(Protocol):
    """Persistence contract for card metadata and scheduling state."""

    async def create(self, record: CardRecord) -> CardRecord:
        """Persist a new card record."""

    async def get_by_id(self, card_id: UUID) -> CardRecord | None:
        """Fetch a single card record by ID."""

    async def list_by_filter(
        self,
        card_filter: CardFilter,
    ) -> list[CardRecord]:
        """List card records matching all filter criteria."""

    async def get_next_due(
        self,
        deck_id: UUID,
        now: datetime,
    ) -> CardRecord | None:
        """Fetch the earliest due card in a deck as of ``now``."""

    async def update(self, record: CardRecord) -> CardRecord | None:
        """Persist updated card metadata and scheduling state."""

    async def delete(self, card_id: UUID) -> CardRecord | None:
        """Delete a card by ID and return the removed record, if any."""


class ReviewLogRepository(Protocol):
    """Persistence contract for card review history."""

    async def create(self, review_log: ReviewLog) -> ReviewLog:
        """Persist a single review log entry."""

    async def list_by_card(self, card_id: UUID) -> list[ReviewLog]:
        """Return review history for a card, newest first."""


class CardContentStorage(Protocol):
    """Storage contract for card Markdown side files."""

    async def ensure_base_dir(self) -> None:
        """Ensure the root directory for card files exists."""

    async def read(self, relative_path: str) -> CardContent:
        """Read and parse a card Markdown file."""

    async def write(
        self,
        relative_path: str,
        card_content: CardContent,
    ) -> None:
        """Write card Markdown content atomically."""

    async def delete(self, relative_path: str) -> None:
        """Delete a card Markdown file if present."""


class UnitOfWork(Protocol):
    """Transactional scope exposing repositories bound to one connection."""

    @property
    def decks(self) -> DeckRepository:
        """Return the transactional deck repository."""

    @property
    def cards(self) -> CardRepository:
        """Return the transactional card repository."""

    @property
    def reviews(self) -> ReviewLogRepository:
        """Return the transactional review log repository."""

    @property
    def stats(self) -> StatsRepository:
        """Return the transactional statistics repository."""


class UnitOfWorkFactory(Protocol):
    """Factory opening transactional ``UnitOfWork`` scopes."""

    def begin(self) -> AbstractAsyncContextManager[UnitOfWork]:
        """Open a transaction and yield bound repositories."""


class Scheduler(Protocol):
    """Spaced repetition scheduling algorithm contract."""

    @property
    def desired_retention(self) -> float:
        """Return target retention probability in ``(0, 1)``."""

    def create_initial_schedule(self, now: datetime) -> CardSchedule:
        """Build the initial scheduling state for a brand-new card."""

    def review(
        self,
        schedule: CardSchedule,
        rating: Rating,
        now: datetime,
    ) -> ReviewOutcome:
        """Compute the updated schedule and scheduled interval for a review."""

    def get_retrievability(
        self,
        schedule: CardSchedule,
        at: datetime,
    ) -> float | None:
        """Return predicted recall probability at ``at``, or None if unreviewed."""
