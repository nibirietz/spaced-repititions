"""Unit tests for CardService and PG/Markdown rollback consistency."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from spaced_repetitions.domain.exceptions import NotFoundError, ValidationError
from spaced_repetitions.domain.models import (
    CardContent,
    CardFilter,
    CardState,
    build_card_relative_path,
)
from spaced_repetitions.domain.scheduler import FsrsScheduler
from spaced_repetitions.service.cards import (
    CardService,
    CreateCardCommand,
    UpdateCardCommand,
)
from spaced_repetitions.service.decks import DeckService
from tests.unit.service.fakes import FakeUnitOfWorkFactory, InMemoryCardStorage

BASE_TIME = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


def _make_services() -> tuple[
    DeckService,
    CardService,
    FakeUnitOfWorkFactory,
    InMemoryCardStorage,
]:
    uow_factory = FakeUnitOfWorkFactory()
    storage = InMemoryCardStorage()
    scheduler = FsrsScheduler(enable_fuzzing=False)
    deck_service = DeckService(uow_factory, storage)
    card_service = CardService(uow_factory, storage, scheduler)
    return deck_service, card_service, uow_factory, storage


async def test_create_and_get_card_persists_db_and_markdown() -> None:
    """Creating a card writes Markdown and persists normalized DB metadata."""
    deck_service, card_service, _, storage = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)

    created = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="  Decorators  ",
            front="What is a decorator?",
            back="A callable wrapping a function.",
            tags=(" python ", "functions", "python"),
        ),
        now=BASE_TIME,
    )
    fetched = await card_service.get_card(created.record.id)

    assert fetched == created
    assert fetched.record.name == "Decorators"
    assert fetched.record.tags == ("python", "functions")
    assert fetched.record.schedule.state is CardState.LEARNING
    assert fetched.record.schedule.due_at == BASE_TIME
    assert fetched.record.file_path == build_card_relative_path(
        deck.id,
        created.record.id,
    )
    assert storage.files[fetched.record.file_path] == CardContent(
        front="What is a decorator?",
        back="A callable wrapping a function.",
    )


async def test_create_card_missing_deck_cleans_up_markdown_file() -> None:
    """If DB insert fails with NotFoundError, the written `.md` file is removed."""
    _, card_service, _, storage = _make_services()

    with pytest.raises(NotFoundError):
        await card_service.create_card(
            CreateCardCommand(
                deck_id=uuid4(),
                name="Orphan",
                front="Q",
                back="A",
            ),
            now=BASE_TIME,
        )

    assert storage.files == {}


async def test_create_card_db_failure_cleans_up_markdown_file() -> None:
    """Any DB failure during card creation deletes the newly written `.md` file."""
    deck_service, card_service, uow_factory, storage = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)
    uow_factory.state.card_create_error = RuntimeError("db unavailable")

    with pytest.raises(RuntimeError, match="db unavailable"):
        await card_service.create_card(
            CreateCardCommand(
                deck_id=deck.id,
                name="Boom",
                front="Q",
                back="A",
            ),
            now=BASE_TIME,
        )

    assert storage.files == {}
    assert uow_factory.state.cards == {}


async def test_create_card_validation_errors() -> None:
    """Blank names, blank tags, and naive timestamps raise ValidationError."""
    deck_service, card_service, _, storage = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)

    with pytest.raises(ValidationError):
        await card_service.create_card(
            CreateCardCommand(deck_id=deck.id, name="   ", front="Q", back="A"),
            now=BASE_TIME,
        )

    with pytest.raises(ValidationError):
        await card_service.create_card(
            CreateCardCommand(
                deck_id=deck.id,
                name="Valid",
                front="Q",
                back="A",
                tags=("ok", "  "),
            ),
            now=BASE_TIME,
        )

    with pytest.raises(ValidationError):
        await card_service.create_card(
            CreateCardCommand(deck_id=deck.id, name="Valid", front="Q", back="A"),
            now=datetime(2026, 6, 1, 12, 0),
        )

    assert storage.files == {}


async def test_list_cards_with_filters_and_list_deck_cards() -> None:
    """Filtering works by name, deck_id, deck_name, and tag."""
    deck_service, card_service, _, _ = _make_services()
    py_deck = await deck_service.create_deck("Python", now=BASE_TIME)
    db_deck = await deck_service.create_deck("Postgres", now=BASE_TIME)

    py_card = await card_service.create_card(
        CreateCardCommand(
            deck_id=py_deck.id,
            name="Async Generators",
            front="Q1",
            back="A1",
            tags=("async", "python"),
        ),
        now=BASE_TIME,
    )
    db_card = await card_service.create_card(
        CreateCardCommand(
            deck_id=db_deck.id,
            name="GIN Index",
            front="Q2",
            back="A2",
            tags=("index", "sql"),
        ),
        now=BASE_TIME + timedelta(seconds=1),
    )

    all_cards = await card_service.list_cards()
    assert [card.id for card in all_cards] == [
        py_card.record.id,
        db_card.record.id,
    ]

    by_name = await card_service.list_cards(CardFilter(name="generator"))
    assert [card.id for card in by_name] == [py_card.record.id]

    by_deck_name = await card_service.list_cards(CardFilter(deck_name="Postgres"))
    assert [card.id for card in by_deck_name] == [db_card.record.id]

    by_tag = await card_service.list_cards(CardFilter(tag="async"))
    assert [card.id for card in by_tag] == [py_card.record.id]

    deck_cards = await card_service.list_deck_cards(py_deck.id)
    assert [card.id for card in deck_cards] == [py_card.record.id]

    with pytest.raises(NotFoundError):
        await card_service.list_deck_cards(uuid4())


async def test_update_card_in_place_updates_db_and_markdown() -> None:
    """Updating a card within the same deck updates both DB and `.md`."""
    deck_service, card_service, _, storage = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)
    created = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="Old Name",
            front="Old Q",
            back="Old A",
            tags=("v1",),
        ),
        now=BASE_TIME,
    )
    later = BASE_TIME + timedelta(minutes=30)

    updated = await card_service.update_card(
        created.record.id,
        UpdateCardCommand(
            name="New Name",
            front="New Q",
            tags=("v2", "updated"),
        ),
        now=later,
    )

    assert updated.record.name == "New Name"
    assert updated.record.tags == ("v2", "updated")
    assert updated.record.updated_at == later
    assert updated.sides == CardContent(front="New Q", back="Old A")
    assert storage.files[created.record.file_path] == updated.sides


async def test_update_card_db_failure_restores_markdown_backup() -> None:
    """If DB update fails, the modified `.md` file is restored to its backup."""
    deck_service, card_service, uow_factory, storage = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)
    created = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="Card",
            front="Original Q",
            back="Original A",
        ),
        now=BASE_TIME,
    )
    uow_factory.state.card_update_error = RuntimeError("db write failed")

    with pytest.raises(RuntimeError, match="db write failed"):
        await card_service.update_card(
            created.record.id,
            UpdateCardCommand(front="Modified Q", back="Modified A"),
            now=BASE_TIME + timedelta(minutes=5),
        )

    assert storage.files[created.record.file_path] == CardContent(
        front="Original Q",
        back="Original A",
    )


async def test_update_card_moves_deck_and_deletes_old_file() -> None:
    """Moving a card to another deck writes the new path and removes the old."""
    deck_service, card_service, _, storage = _make_services()
    source_deck = await deck_service.create_deck("Source", now=BASE_TIME)
    target_deck = await deck_service.create_deck("Target", now=BASE_TIME)
    created = await card_service.create_card(
        CreateCardCommand(
            deck_id=source_deck.id,
            name="Movable",
            front="Q",
            back="A",
        ),
        now=BASE_TIME,
    )
    old_path = created.record.file_path

    moved = await card_service.update_card(
        created.record.id,
        UpdateCardCommand(deck_id=target_deck.id, back="Updated A"),
        now=BASE_TIME + timedelta(minutes=10),
    )

    new_path = build_card_relative_path(target_deck.id, created.record.id)
    assert moved.record.deck_id == target_deck.id
    assert moved.record.file_path == new_path
    assert old_path not in storage.files
    assert storage.files[new_path] == CardContent(front="Q", back="Updated A")


async def test_update_card_move_to_missing_deck_rolls_back_new_file() -> None:
    """Failed move cleans up the new `.md` file and keeps the old file intact."""
    deck_service, card_service, _, storage = _make_services()
    source_deck = await deck_service.create_deck("Source", now=BASE_TIME)
    created = await card_service.create_card(
        CreateCardCommand(
            deck_id=source_deck.id,
            name="Stay Put",
            front="Q",
            back="A",
        ),
        now=BASE_TIME,
    )
    missing_deck_id = uuid4()

    with pytest.raises(NotFoundError):
        await card_service.update_card(
            created.record.id,
            UpdateCardCommand(deck_id=missing_deck_id, front="New Q"),
            now=BASE_TIME + timedelta(minutes=10),
        )

    assert list(storage.files.keys()) == [created.record.file_path]
    assert storage.files[created.record.file_path] == CardContent(
        front="Q",
        back="A",
    )


async def test_get_update_and_delete_missing_card_raise_not_found() -> None:
    """Missing cards raise NotFoundError across get, update, and delete."""
    _, card_service, _, _ = _make_services()
    missing_id = uuid4()

    with pytest.raises(NotFoundError):
        await card_service.get_card(missing_id)

    with pytest.raises(NotFoundError):
        await card_service.update_card(
            missing_id,
            UpdateCardCommand(name="Ghost"),
            now=BASE_TIME,
        )

    with pytest.raises(NotFoundError):
        await card_service.delete_card(missing_id)


async def test_delete_card_removes_db_record_and_markdown_file() -> None:
    """Deleting a card removes it from both DB and Markdown storage."""
    deck_service, card_service, uow_factory, storage = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)
    created = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="Ephemeral",
            front="Q",
            back="A",
        ),
        now=BASE_TIME,
    )

    await card_service.delete_card(created.record.id)

    assert created.record.id not in uow_factory.state.cards
    assert created.record.file_path not in storage.files
