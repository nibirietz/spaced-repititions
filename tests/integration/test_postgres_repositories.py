"""Integration tests for PostgreSQL repositories and Unit of Work."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from spaced_repetitions.domain.exceptions import ConflictError, NotFoundError
from spaced_repetitions.domain.models import (
    CardFilter,
    CardRecord,
    CardSchedule,
    CardState,
    Deck,
    Rating,
    ReviewLog,
)
from spaced_repetitions.repository.db import Database
from spaced_repetitions.repository.uow import PostgresUnitOfWorkFactory

pytestmark = pytest.mark.integration


def _make_deck(name: str, now: datetime) -> Deck:
    return Deck(
        id=uuid4(),
        name=name,
        description=f"Description for {name}",
        created_at=now,
        updated_at=now,
    )


def _make_card_record(
    deck_id: UUID,
    name: str,
    due_at: datetime,
    now: datetime,
    tags: tuple[str, ...] = (),
) -> CardRecord:
    card_id = uuid4()
    return CardRecord(
        id=card_id,
        deck_id=deck_id,
        name=name,
        file_path=f"{deck_id}/{card_id}.md",
        tags=tags,
        schedule=CardSchedule(
            state=CardState.LEARNING,
            step=0,
            stability=None,
            difficulty=None,
            due_at=due_at,
            last_review_at=None,
            reps=0,
            lapses=0,
        ),
        created_at=now,
        updated_at=now,
    )


async def test_deck_crud_and_stats(database: Database) -> None:
    """Decks support CRUD, uniqueness enforcement, and due card stats."""
    uow_factory = PostgresUnitOfWorkFactory(database)
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    deck = _make_deck("Python", now)

    async with uow_factory.begin() as uow:
        created = await uow.decks.create(deck)
        assert created == deck
        assert await uow.decks.get_by_id(deck.id) == deck
        assert await uow.decks.get_by_name("Python") == deck

        due_card = _make_card_record(
            deck.id,
            "GIL",
            due_at=now - timedelta(minutes=5),
            now=now,
        )
        future_card = _make_card_record(
            deck.id,
            "asyncio",
            due_at=now + timedelta(days=2),
            now=now,
        )
        await uow.cards.create(due_card)
        await uow.cards.create(future_card)

        stats = await uow.decks.list_with_stats(now)
        assert len(stats) == 1
        assert stats[0].deck == deck
        assert stats[0].total_cards == 2
        assert stats[0].due_cards == 1

        updated_at = now + timedelta(minutes=1)
        updated = await uow.decks.update(
            deck.id,
            name="Python 3.14",
            description="Updated",
            updated_at=updated_at,
        )
        assert updated is not None
        assert updated.name == "Python 3.14"

    with pytest.raises(ConflictError):
        async with uow_factory.begin() as uow:
            await uow.decks.create(_make_deck("Python 3.14", now))

    async with uow_factory.begin() as uow:
        assert await uow.decks.delete(deck.id) is True
        assert await uow.decks.delete(deck.id) is False
        assert await uow.cards.list_by_filter(CardFilter(deck_id=deck.id)) == []


async def test_card_filtering_and_next_due(database: Database) -> None:
    """Cards can be filtered by name, deck_id, deck_name, tag and queried by due_at."""
    uow_factory = PostgresUnitOfWorkFactory(database)
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    async with uow_factory.begin() as uow:
        py_deck = await uow.decks.create(_make_deck("Python", now))
        sql_deck = await uow.decks.create(_make_deck("SQL", now))

        c_earliest = await uow.cards.create(
            _make_card_record(
                py_deck.id,
                "Decorators",
                due_at=now - timedelta(hours=2),
                now=now,
                tags=("core", "syntax"),
            ),
        )
        c_later = await uow.cards.create(
            _make_card_record(
                py_deck.id,
                "Dataclasses",
                due_at=now - timedelta(minutes=10),
                now=now + timedelta(seconds=1),
                tags=("core",),
            ),
        )
        c_future = await uow.cards.create(
            _make_card_record(
                py_deck.id,
                "Metaclasses",
                due_at=now + timedelta(days=1),
                now=now + timedelta(seconds=2),
                tags=("advanced",),
            ),
        )
        c_sql = await uow.cards.create(
            _make_card_record(
                sql_deck.id,
                "GIN Indexes",
                due_at=now - timedelta(minutes=30),
                now=now + timedelta(seconds=3),
                tags=("postgres", "indexes"),
            ),
        )

        by_tag = await uow.cards.list_by_filter(CardFilter(tag="core"))
        assert [c.id for c in by_tag] == [c_earliest.id, c_later.id]

        by_deck_name = await uow.cards.list_by_filter(
            CardFilter(deck_name="SQL"),
        )
        assert [c.id for c in by_deck_name] == [c_sql.id]

        by_name = await uow.cards.list_by_filter(CardFilter(name="class"))
        assert [c.id for c in by_name] == [c_later.id, c_future.id]

        next_due = await uow.cards.get_next_due(py_deck.id, now)
        assert next_due == c_earliest

        no_due = await uow.cards.get_next_due(
            py_deck.id,
            now - timedelta(hours=3),
        )
        assert no_due is None


async def test_schedule_update_review_logs_and_rollback(
    database: Database,
) -> None:
    """Schedule updates and review logs persist atomically and roll back on error."""
    uow_factory = PostgresUnitOfWorkFactory(database)
    now = datetime(2026, 12, 1, 14, 0, tzinfo=UTC)

    async with uow_factory.begin() as uow:
        deck = await uow.decks.create(_make_deck("Algorithms", now))
        card = await uow.cards.create(
            _make_card_record(deck.id, "FSRS", due_at=now, now=now),
        )

    new_schedule = CardSchedule(
        state=CardState.REVIEW,
        step=None,
        stability=4.5,
        difficulty=5.2,
        due_at=now + timedelta(days=5),
        last_review_at=now,
        reps=1,
        lapses=0,
    )
    review_log = ReviewLog(
        id=uuid4(),
        card_id=card.id,
        rating=Rating.GOOD,
        reviewed_at=now,
        state_before=CardState.LEARNING,
        stability_before=None,
        difficulty_before=None,
        scheduled_days=5,
        review_duration_ms=2300,
    )

    async with uow_factory.begin() as uow:
        updated = await uow.cards.update(
            replace(card, schedule=new_schedule, updated_at=now),
        )
        assert updated is not None
        assert updated.schedule == new_schedule
        saved_log = await uow.reviews.create(review_log)
        assert saved_log == review_log

    async with uow_factory.begin() as uow:
        history = await uow.reviews.list_by_card(card.id)
        assert history == [review_log]

    with pytest.raises(NotFoundError):
        async with uow_factory.begin() as uow:
            await uow.cards.delete(card.id)
            await uow.reviews.create(
                ReviewLog(
                    id=uuid4(),
                    card_id=uuid4(),
                    rating=Rating.AGAIN,
                    reviewed_at=now,
                    state_before=CardState.REVIEW,
                    stability_before=4.5,
                    difficulty_before=5.2,
                    scheduled_days=0,
                ),
            )

    async with uow_factory.begin() as uow:
        still_there = await uow.cards.get_by_id(card.id)
        assert still_there is not None
