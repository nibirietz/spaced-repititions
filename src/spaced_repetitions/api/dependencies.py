"""FastAPI dependency injection wiring and application container."""

from dataclasses import dataclass
from typing import Annotated, cast

from fastapi import Depends, Request

from spaced_repetitions.config import Settings
from spaced_repetitions.domain.ports import CardContentStorage
from spaced_repetitions.domain.scheduler import FsrsScheduler
from spaced_repetitions.repository.db import Database
from spaced_repetitions.repository.markdown_store import MarkdownCardStore
from spaced_repetitions.repository.uow import PostgresUnitOfWorkFactory
from spaced_repetitions.service import (
    CardService,
    DeckService,
    ReviewService,
    StatsService,
)


@dataclass(frozen=True, slots=True)
class AppContainer:
    """Holds initialized infrastructure adapters and application services."""

    database: Database | None
    storage: CardContentStorage
    deck_service: DeckService
    card_service: CardService
    review_service: ReviewService
    stats_service: StatsService


def build_container(settings: Settings) -> AppContainer:
    """Assemble production services backed by PostgreSQL and disk storage."""
    database = Database(dsn=settings.database_url)
    uow_factory = PostgresUnitOfWorkFactory(database)
    storage = MarkdownCardStore(settings.cards_dir)
    scheduler = FsrsScheduler(
        desired_retention=settings.fsrs_desired_retention,
        maximum_interval=settings.fsrs_maximum_interval,
        enable_fuzzing=settings.fsrs_enable_fuzzing,
    )
    return AppContainer(
        database=database,
        storage=storage,
        deck_service=DeckService(uow_factory, storage),
        card_service=CardService(uow_factory, storage, scheduler),
        review_service=ReviewService(uow_factory, storage, scheduler),
        stats_service=StatsService(uow_factory),
    )


def _get_container(request: Request) -> AppContainer:
    return cast(AppContainer, request.app.state.container)


def get_deck_service(request: Request) -> DeckService:
    """Resolve ``DeckService`` from application state."""
    return _get_container(request).deck_service


def get_card_service(request: Request) -> CardService:
    """Resolve ``CardService`` from application state."""
    return _get_container(request).card_service


def get_review_service(request: Request) -> ReviewService:
    """Resolve ``ReviewService`` from application state."""
    return _get_container(request).review_service


def get_stats_service(request: Request) -> StatsService:
    """Resolve ``StatsService`` from application state."""
    return _get_container(request).stats_service


DeckServiceDep = Annotated[DeckService, Depends(get_deck_service)]
CardServiceDep = Annotated[CardService, Depends(get_card_service)]
ReviewServiceDep = Annotated[ReviewService, Depends(get_review_service)]
StatsServiceDep = Annotated[StatsService, Depends(get_stats_service)]
