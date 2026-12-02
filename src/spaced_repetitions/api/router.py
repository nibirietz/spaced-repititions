"""Root FastAPI router aggregating all backend API endpoints."""

from fastapi import APIRouter

from spaced_repetitions.api.cards_router import cards_router
from spaced_repetitions.api.decks_router import decks_router
from spaced_repetitions.api.stats_router import stats_router

api_router = APIRouter()
api_router.include_router(decks_router)
api_router.include_router(cards_router)
api_router.include_router(stats_router)
