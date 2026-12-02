"""HTTP endpoints for spaced repetition statistics."""

from uuid import UUID

from fastapi import APIRouter

from spaced_repetitions.api.dependencies import StatsServiceDep
from spaced_repetitions.api.stats_schemas import StatsOverviewResponse
from spaced_repetitions.service.stats import (
    DEFAULT_FORECAST_DAYS,
    DEFAULT_PERIOD_DAYS,
)

stats_router = APIRouter(prefix="/api/stats", tags=["stats"])


@stats_router.get("")
async def get_stats_overview(
    stats_service: StatsServiceDep,
    deck_id: UUID | None = None,
    days: int = DEFAULT_PERIOD_DAYS,
    forecast_days: int = DEFAULT_FORECAST_DAYS,
) -> StatsOverviewResponse:
    """Return study activity, forecast, retention, and maturity analytics."""
    overview = await stats_service.get_overview(
        deck_id=deck_id,
        days=days,
        forecast_days=forecast_days,
    )
    return StatsOverviewResponse.from_domain(overview)
