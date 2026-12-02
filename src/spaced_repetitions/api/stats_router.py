"""HTTP endpoints for statistics and per-card FSRS forgetting curves."""

from uuid import UUID

from fastapi import APIRouter

from spaced_repetitions.api.dependencies import (
    ReviewServiceDep,
    StatsServiceDep,
)
from spaced_repetitions.api.review_schemas import ForgettingCurveResponse
from spaced_repetitions.api.stats_schemas import StatsOverviewResponse
from spaced_repetitions.service.review import DEFAULT_CURVE_POINTS
from spaced_repetitions.service.stats import (
    DEFAULT_FORECAST_DAYS,
    DEFAULT_PERIOD_DAYS,
)

stats_router = APIRouter(tags=["stats"])


@stats_router.get("/api/stats")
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


@stats_router.get("/api/cards/{card_id}/forgetting-curve")
async def get_card_forgetting_curve(
    card_id: UUID,
    review_service: ReviewServiceDep,
    points: int = DEFAULT_CURVE_POINTS,
) -> ForgettingCurveResponse:
    """Return current FSRS-6 forgetting curve points and DSR metrics."""
    curve = await review_service.get_forgetting_curve(
        card_id,
        points_count=points,
    )
    return ForgettingCurveResponse.from_domain(curve)
