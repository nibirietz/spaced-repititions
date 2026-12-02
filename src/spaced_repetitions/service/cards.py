"""Application service for card CRUD and PG/Markdown consistency."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from spaced_repetitions.domain.card import (
    Card,
    CardContent,
    CardFilter,
    CardRecord,
    build_card_relative_path,
)
from spaced_repetitions.domain.exceptions import NotFoundError
from spaced_repetitions.domain.ports import (
    CardContentStorage,
    Scheduler,
    UnitOfWorkFactory,
)
from spaced_repetitions.service.common import (
    best_effort_delete,
    best_effort_restore,
    normalize_tags,
    resolve_utc_now,
    validate_non_empty_text,
)


@dataclass(frozen=True, slots=True)
class CreateCardCommand:
    """Input payload for creating a new flashcard."""

    deck_id: UUID
    name: str
    front: str
    back: str
    tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class UpdateCardCommand:
    """Partial update payload for modifying an existing flashcard."""

    deck_id: UUID | None = None
    name: str | None = None
    front: str | None = None
    back: str | None = None
    tags: tuple[str, ...] | None = None


def _build_updated_card(
    existing: CardRecord,
    backup_sides: CardContent,
    command: UpdateCardCommand,
    timestamp: datetime,
) -> tuple[CardRecord, CardContent]:
    next_deck_id = existing.deck_id if command.deck_id is None else command.deck_id
    next_name = (
        existing.name
        if command.name is None
        else validate_non_empty_text(command.name, "Card name")
    )
    next_tags = (
        existing.tags
        if command.tags is None
        else normalize_tags(command.tags)
    )
    updated_record = CardRecord(
        id=existing.id,
        deck_id=next_deck_id,
        name=next_name,
        file_path=build_card_relative_path(next_deck_id, existing.id),
        tags=next_tags,
        schedule=existing.schedule,
        created_at=existing.created_at,
        updated_at=timestamp,
    )
    next_sides = CardContent(
        front=backup_sides.front if command.front is None else command.front,
        back=backup_sides.back if command.back is None else command.back,
    )
    return updated_record, next_sides


def _build_new_card_record(
    command: CreateCardCommand,
    timestamp: datetime,
    scheduler: Scheduler,
) -> CardRecord:
    card_id = uuid4()
    return CardRecord(
        id=card_id,
        deck_id=command.deck_id,
        name=validate_non_empty_text(command.name, "Card name"),
        file_path=build_card_relative_path(command.deck_id, card_id),
        tags=normalize_tags(command.tags),
        schedule=scheduler.create_initial_schedule(timestamp),
        created_at=timestamp,
        updated_at=timestamp,
    )


async def _persist_card_update(
    uow_factory: UnitOfWorkFactory,
    record: CardRecord,
) -> CardRecord:
    async with uow_factory.begin() as uow:
        persisted = await uow.cards.update(record)
    if persisted is None:
        raise NotFoundError(f"Card {record.id} not found")
    return persisted


async def _sync_card_update(
    uow_factory: UnitOfWorkFactory,
    storage: CardContentStorage,
    existing: CardRecord,
    backup_sides: CardContent,
    updated_pair: tuple[CardRecord, CardContent],
) -> Card:
    updated_record, next_sides = updated_pair
    moved = updated_record.file_path != existing.file_path
    should_write = moved or next_sides != backup_sides

    if should_write:
        await storage.write(updated_record.file_path, next_sides)

    try:
        persisted = await _persist_card_update(uow_factory, updated_record)
    except Exception:
        if moved:
            await best_effort_delete(storage, updated_record.file_path)
        elif should_write:
            await best_effort_restore(storage, existing.file_path, backup_sides)
        raise

    if moved:
        await storage.delete(existing.file_path)
    return Card(record=persisted, sides=next_sides)


class CardService:
    """Coordinates card metadata in PostgreSQL and content in Markdown files."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        storage: CardContentStorage,
        scheduler: Scheduler,
    ) -> None:
        """Store repository factory, Markdown store, and FSRS scheduler."""
        self._uow_factory = uow_factory
        self._storage = storage
        self._scheduler = scheduler

    async def create_card(
        self,
        command: CreateCardCommand,
        *,
        now: datetime | None = None,
    ) -> Card:
        """Write card Markdown first, then persist metadata with rollback."""
        record = _build_new_card_record(
            command,
            resolve_utc_now(now),
            self._scheduler,
        )
        sides = CardContent(front=command.front, back=command.back)
        await self._storage.write(record.file_path, sides)
        try:
            async with self._uow_factory.begin() as uow:
                persisted = await uow.cards.create(record)
        except Exception:
            await best_effort_delete(self._storage, record.file_path)
            raise
        return Card(record=persisted, sides=sides)

    async def get_card(self, card_id: UUID) -> Card:
        """Fetch card metadata from PostgreSQL and load its Markdown sides."""
        async with self._uow_factory.begin() as uow:
            record = await uow.cards.get_by_id(card_id)
        if record is None:
            raise NotFoundError(f"Card {card_id} not found")
        sides = await self._storage.read(record.file_path)
        return Card(record=record, sides=sides)

    async def list_cards(
        self,
        card_filter: CardFilter | None = None,
    ) -> list[CardRecord]:
        """List card metadata records matching the optional filter."""
        effective_filter = CardFilter() if card_filter is None else card_filter
        async with self._uow_factory.begin() as uow:
            return await uow.cards.list_by_filter(effective_filter)

    async def list_deck_cards(self, deck_id: UUID) -> list[CardRecord]:
        """List all card records belonging to an existing deck."""
        async with self._uow_factory.begin() as uow:
            deck = await uow.decks.get_by_id(deck_id)
            if deck is None:
                raise NotFoundError(f"Deck {deck_id} not found")
            return await uow.cards.list_by_filter(CardFilter(deck_id=deck_id))

    async def update_card(
        self,
        card_id: UUID,
        command: UpdateCardCommand,
        *,
        now: datetime | None = None,
    ) -> Card:
        """Update card content and metadata, rolling back `.md` on DB failure."""
        timestamp = resolve_utc_now(now)
        async with self._uow_factory.begin() as uow:
            existing = await uow.cards.get_by_id(card_id)
        if existing is None:
            raise NotFoundError(f"Card {card_id} not found")
        backup_sides = await self._storage.read(existing.file_path)
        updated_pair = _build_updated_card(
            existing,
            backup_sides,
            command,
            timestamp,
        )
        return await _sync_card_update(
            self._uow_factory,
            self._storage,
            existing,
            backup_sides,
            updated_pair,
        )

    async def delete_card(self, card_id: UUID) -> None:
        """Delete card metadata in PostgreSQL and then remove its `.md` file."""
        async with self._uow_factory.begin() as uow:
            deleted = await uow.cards.delete(card_id)
        if deleted is None:
            raise NotFoundError(f"Card {card_id} not found")
        await self._storage.delete(deleted.file_path)
