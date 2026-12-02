"""Application service for managing flashcard decks."""

import asyncio
from datetime import datetime
from uuid import UUID, uuid4

from spaced_repetitions.domain.card import CardFilter
from spaced_repetitions.domain.deck import Deck, DeckStats
from spaced_repetitions.domain.exceptions import NotFoundError
from spaced_repetitions.domain.ports import (
    CardContentStorage,
    UnitOfWorkFactory,
)
from spaced_repetitions.service.common import (
    resolve_utc_now,
    validate_non_empty_text,
)


class DeckService:
    """Coordinates deck CRUD operations and cleanup of card Markdown files."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        storage: CardContentStorage,
    ) -> None:
        """Store transactional unit-of-work factory and card file storage."""
        self._uow_factory = uow_factory
        self._storage = storage

    async def create_deck(
        self,
        name: str,
        description: str = "",
        *,
        now: datetime | None = None,
    ) -> Deck:
        """Create and persist a new deck."""
        cleaned_name = validate_non_empty_text(name, "Deck name")
        timestamp = resolve_utc_now(now)
        deck = Deck(
            id=uuid4(),
            name=cleaned_name,
            description=description,
            created_at=timestamp,
            updated_at=timestamp,
        )
        async with self._uow_factory.begin() as uow:
            return await uow.decks.create(deck)

    async def get_deck(self, deck_id: UUID) -> Deck:
        """Fetch a deck by ID or raise ``NotFoundError``."""
        async with self._uow_factory.begin() as uow:
            deck = await uow.decks.get_by_id(deck_id)
        if deck is None:
            raise NotFoundError(f"Deck {deck_id} not found")
        return deck

    async def list_decks(
        self,
        *,
        now: datetime | None = None,
    ) -> list[DeckStats]:
        """List all decks together with total and due card counts."""
        timestamp = resolve_utc_now(now)
        async with self._uow_factory.begin() as uow:
            return await uow.decks.list_with_stats(timestamp)

    async def update_deck(
        self,
        deck_id: UUID,
        *,
        name: str | None = None,
        description: str | None = None,
        now: datetime | None = None,
    ) -> Deck:
        """Update deck metadata fields and return the persisted deck."""
        cleaned_name = (
            None
            if name is None
            else validate_non_empty_text(name, "Deck name")
        )
        timestamp = resolve_utc_now(now)
        async with self._uow_factory.begin() as uow:
            existing = await uow.decks.get_by_id(deck_id)
            if existing is None:
                raise NotFoundError(f"Deck {deck_id} not found")
            updated = await uow.decks.update(
                deck_id,
                existing.name if cleaned_name is None else cleaned_name,
                existing.description if description is None else description,
                timestamp,
            )
        if updated is None:
            raise NotFoundError(f"Deck {deck_id} not found")
        return updated

    async def delete_deck(self, deck_id: UUID) -> None:
        """Delete a deck in PostgreSQL and remove all its card ``.md`` files."""
        async with self._uow_factory.begin() as uow:
            if await uow.decks.get_by_id(deck_id) is None:
                raise NotFoundError(f"Deck {deck_id} not found")
            deck_cards = await uow.cards.list_by_filter(
                CardFilter(deck_id=deck_id),
            )
            file_paths = [card.file_path for card in deck_cards]
            if not await uow.decks.delete(deck_id):
                raise NotFoundError(f"Deck {deck_id} not found")

        await asyncio.gather(
            *(self._storage.delete(file_path) for file_path in file_paths),
        )
