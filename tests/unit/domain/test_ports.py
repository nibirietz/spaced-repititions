"""Static and runtime conformance checks for domain Protocol ports."""

from pathlib import Path
from typing import cast

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from spaced_repetitions.domain.ports import (
    CardContentStorage,
    CardRepository,
    DeckRepository,
    ReviewLogRepository,
    Scheduler,
    StatsRepository,
    UnitOfWork,
    UnitOfWorkFactory,
)
from spaced_repetitions.domain.scheduler import FsrsScheduler
from spaced_repetitions.repository.cards import PostgresCardRepository
from spaced_repetitions.repository.db import Database
from spaced_repetitions.repository.decks import PostgresDeckRepository
from spaced_repetitions.repository.markdown_store import MarkdownCardStore
from spaced_repetitions.repository.reviews import PostgresReviewLogRepository
from spaced_repetitions.repository.stats import PostgresStatsRepository
from spaced_repetitions.repository.uow import (
    PostgresUnitOfWork,
    PostgresUnitOfWorkFactory,
)


def test_adapters_conform_to_domain_protocols(tmp_path: Path) -> None:
    """Concrete repository and scheduler adapters match domain Protocols."""
    dummy_conn = cast(AsyncConnection[DictRow], object())
    dummy_db = Database("postgresql://user:pass@localhost:5432/db")

    deck_repo: DeckRepository = PostgresDeckRepository(dummy_conn)
    card_repo: CardRepository = PostgresCardRepository(dummy_conn)
    review_repo: ReviewLogRepository = PostgresReviewLogRepository(dummy_conn)
    stats_repo: StatsRepository = PostgresStatsRepository(dummy_conn)
    storage: CardContentStorage = MarkdownCardStore(tmp_path)
    uow: UnitOfWork = PostgresUnitOfWork(dummy_conn)
    uow_factory: UnitOfWorkFactory = PostgresUnitOfWorkFactory(dummy_db)
    scheduler: Scheduler = FsrsScheduler(enable_fuzzing=False)

    assert deck_repo is not None
    assert card_repo is not None
    assert review_repo is not None
    assert stats_repo is not None
    assert storage is not None
    assert uow is not None
    assert uow_factory is not None
    assert scheduler is not None
