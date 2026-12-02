"""HTTP endpoints for decks and deck-scoped card queries."""

from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter, Response

from spaced_repetitions.api.card_schemas import (
    CardDetailResponse,
    CardSummaryResponse,
)
from spaced_repetitions.api.deck_schemas import (
    DeckCreateRequest,
    DeckResponse,
    DeckStatsResponse,
    DeckUpdateRequest,
)
from spaced_repetitions.api.dependencies import (
    CardServiceDep,
    DeckServiceDep,
    ReviewServiceDep,
)

decks_router = APIRouter(prefix="/api/decks", tags=["decks"])


@decks_router.post("", status_code=HTTPStatus.CREATED)
async def create_deck(
    payload: DeckCreateRequest,
    deck_service: DeckServiceDep,
) -> DeckResponse:
    """Create a new flashcard deck."""
    deck = await deck_service.create_deck(
        name=payload.name,
        description=payload.description,
    )
    return DeckResponse.from_domain(deck)


@decks_router.get("")
async def list_decks(
    deck_service: DeckServiceDep,
) -> list[DeckStatsResponse]:
    """List all decks together with card counts."""
    stats_list = await deck_service.list_decks()
    return [DeckStatsResponse.from_stats(stats) for stats in stats_list]


@decks_router.get("/{deck_id}")
async def get_deck(
    deck_id: UUID,
    deck_service: DeckServiceDep,
) -> DeckResponse:
    """Fetch a single deck by ID."""
    deck = await deck_service.get_deck(deck_id)
    return DeckResponse.from_domain(deck)


@decks_router.patch("/{deck_id}")
async def update_deck(
    deck_id: UUID,
    payload: DeckUpdateRequest,
    deck_service: DeckServiceDep,
) -> DeckResponse:
    """Update a deck's name and/or description."""
    deck = await deck_service.update_deck(
        deck_id,
        name=payload.name,
        description=payload.description,
    )
    return DeckResponse.from_domain(deck)


@decks_router.delete("/{deck_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_deck(
    deck_id: UUID,
    deck_service: DeckServiceDep,
) -> Response:
    """Delete a deck and all card Markdown files inside it."""
    await deck_service.delete_deck(deck_id)
    return Response(status_code=HTTPStatus.NO_CONTENT)


@decks_router.get("/{deck_id}/cards")
async def list_deck_cards(
    deck_id: UUID,
    card_service: CardServiceDep,
) -> list[CardSummaryResponse]:
    """List all cards belonging to a deck."""
    records = await card_service.list_deck_cards(deck_id)
    return [CardSummaryResponse.from_record(record) for record in records]


@decks_router.get(
    "/{deck_id}/cards/next",
    response_model=CardDetailResponse | None,
)
async def get_next_card(
    deck_id: UUID,
    review_service: ReviewServiceDep,
) -> CardDetailResponse | Response:
    """Return the earliest due card for a deck, or 204 if none are due."""
    next_card = await review_service.get_next_card(deck_id)
    if next_card is None:
        return Response(status_code=HTTPStatus.NO_CONTENT)
    return CardDetailResponse.from_card(next_card)
