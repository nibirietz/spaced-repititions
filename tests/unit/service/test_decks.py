"""Unit tests for DeckService."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from spaced_repetitions.domain.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationError,
)
from spaced_repetitions.domain.models import Rating
from spaced_repetitions.domain.scheduler import FsrsScheduler
from spaced_repetitions.service.cards import CardService, CreateCardCommand
from spaced_repetitions.service.decks import DeckService
from spaced_repetitions.service.review import ReviewService
from tests.unit.service.fakes import FakeUnitOfWorkFactory, InMemoryCardStorage

BASE_TIME = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


def _make_services() -> tuple[
    DeckService,
    CardService,
    ReviewService,
    FakeUnitOfWorkFactory,
    InMemoryCardStorage,
]:
    uow_factory = FakeUnitOfWorkFactory()
    storage = InMemoryCardStorage()
    scheduler = FsrsScheduler(enable_fuzzing=False)
    deck_service = DeckService(uow_factory, storage)
    card_service = CardService(uow_factory, storage, scheduler)
    review_service = ReviewService(uow_factory, storage, scheduler)
    return deck_service, card_service, review_service, uow_factory, storage


async def test_create_and_get_deck() -> None:
    """Creating a deck trims its name and persists it."""
    deck_service, _, _, _, _ = _make_services()

    created = await deck_service.create_deck(
        "  Python  ",
        "Core Python cards",
        now=BASE_TIME,
    )
    fetched = await deck_service.get_deck(created.id)

    assert fetched == created
    assert fetched.name == "Python"
    assert fetched.description == "Core Python cards"
    assert fetched.created_at == BASE_TIME
    assert fetched.updated_at == BASE_TIME


async def test_create_duplicate_deck_raises_conflict() -> None:
    """Creating two decks with the same name raises ConflictError."""
    deck_service, _, _, _, _ = _make_services()
    await deck_service.create_deck("Python", now=BASE_TIME)

    with pytest.raises(ConflictError):
        await deck_service.create_deck("Python", now=BASE_TIME)


@pytest.mark.parametrize("blank_name", ["", "   ", "\t\n"])
async def test_create_blank_deck_name_raises_validation_error(
    blank_name: str,
) -> None:
    """Blank deck names are rejected with ValidationError."""
    deck_service, _, _, _, _ = _make_services()

    with pytest.raises(ValidationError):
        await deck_service.create_deck(blank_name, now=BASE_TIME)


async def test_get_missing_deck_raises_not_found() -> None:
    """Fetching a non-existent deck raises NotFoundError."""
    deck_service, _, _, _, _ = _make_services()

    with pytest.raises(NotFoundError):
        await deck_service.get_deck(uuid4())


async def test_list_decks_with_stats() -> None:
    """Listing decks returns accurate total and due card counts."""
    deck_service, card_service, review_service, _, _ = _make_services()
    python_deck = await deck_service.create_deck("Python", now=BASE_TIME)
    sql_deck = await deck_service.create_deck(
        "SQL",
        now=BASE_TIME + timedelta(seconds=1),
    )

    due_card = await card_service.create_card(
        CreateCardCommand(
            deck_id=python_deck.id,
            name="GIL",
            front="What is GIL?",
            back="Global Interpreter Lock",
        ),
        now=BASE_TIME,
    )
    reviewed_card = await card_service.create_card(
        CreateCardCommand(
            deck_id=python_deck.id,
            name="Asyncio",
            front="What is asyncio?",
            back="Event loop library",
        ),
        now=BASE_TIME,
    )
    # Push the second card into the future by reviewing it as EASY.
    await review_service.review_card(
        reviewed_card.record.id,
        Rating.EASY,
        now=BASE_TIME,
    )

    stats = await deck_service.list_decks(now=BASE_TIME)

    assert len(stats) == 2
    assert stats[0].deck.id == python_deck.id
    assert stats[0].total_cards == 2
    assert stats[0].due_cards == 1
    assert stats[1].deck.id == sql_deck.id
    assert stats[1].total_cards == 0
    assert stats[1].due_cards == 0
    assert due_card.record.schedule.due_at <= BASE_TIME


async def test_update_deck_partial_and_full() -> None:
    """Partial updates preserve omitted fields and refresh updated_at."""
    deck_service, _, _, _, _ = _make_services()
    created = await deck_service.create_deck(
        "Python",
        "Initial description",
        now=BASE_TIME,
    )
    later = BASE_TIME + timedelta(hours=1)

    renamed = await deck_service.update_deck(
        created.id,
        name="  Python 3.14  ",
        now=later,
    )
    assert renamed.name == "Python 3.14"
    assert renamed.description == "Initial description"
    assert renamed.updated_at == later

    redescribed = await deck_service.update_deck(
        created.id,
        description="Updated description",
        now=later + timedelta(hours=1),
    )
    assert redescribed.name == "Python 3.14"
    assert redescribed.description == "Updated description"


async def test_update_deck_error_cases() -> None:
    """Updating detects conflicts, blank names, and missing decks."""
    deck_service, _, _, _, _ = _make_services()
    first = await deck_service.create_deck("Deck A", now=BASE_TIME)
    second = await deck_service.create_deck("Deck B", now=BASE_TIME)

    with pytest.raises(ConflictError):
        await deck_service.update_deck(second.id, name=first.name, now=BASE_TIME)

    with pytest.raises(ValidationError):
        await deck_service.update_deck(first.id, name="   ", now=BASE_TIME)

    with pytest.raises(NotFoundError):
        await deck_service.update_deck(uuid4(), name="Ghost", now=BASE_TIME)


async def test_delete_deck_removes_cards_and_markdown_files() -> None:
    """Deleting a deck removes its DB records and deletes all card `.md` files."""
    deck_service, card_service, _, uow_factory, storage = _make_services()
    deck = await deck_service.create_deck("Algorithms", now=BASE_TIME)
    other_deck = await deck_service.create_deck("Other", now=BASE_TIME)

    card_one = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="Binary Search",
            front="Complexity?",
            back="O(log n)",
        ),
        now=BASE_TIME,
    )
    card_two = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="Merge Sort",
            front="Complexity?",
            back="O(n log n)",
        ),
        now=BASE_TIME,
    )
    untouched = await card_service.create_card(
        CreateCardCommand(
            deck_id=other_deck.id,
            name="Keep Me",
            front="Q",
            back="A",
        ),
        now=BASE_TIME,
    )

    await deck_service.delete_deck(deck.id)

    assert deck.id not in uow_factory.state.decks
    assert card_one.record.id not in uow_factory.state.cards
    assert card_two.record.id not in uow_factory.state.cards
    assert card_one.record.file_path not in storage.files
    assert card_two.record.file_path not in storage.files
    assert untouched.record.file_path in storage.files


async def test_delete_missing_deck_raises_not_found() -> None:
    """Deleting a non-existent deck raises NotFoundError."""
    deck_service, _, _, _, _ = _make_services()

    with pytest.raises(NotFoundError):
        await deck_service.delete_deck(uuid4())
