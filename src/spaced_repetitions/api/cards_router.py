"""HTTP endpoints for flashcards and FSRS review submission/history."""

from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter, Response

from spaced_repetitions.api.card_schemas import (
    CardCreateRequest,
    CardDetailResponse,
    CardSummaryResponse,
    CardUpdateRequest,
)
from spaced_repetitions.api.dependencies import (
    CardServiceDep,
    ReviewServiceDep,
)
from spaced_repetitions.api.review_schemas import (
    ReviewCreateRequest,
    ReviewLogResponse,
    ReviewResultResponse,
)
from spaced_repetitions.domain.card import CardFilter
from spaced_repetitions.service.cards import (
    CreateCardCommand,
    UpdateCardCommand,
)

cards_router = APIRouter(prefix="/api/cards", tags=["cards"])


@cards_router.post("", status_code=HTTPStatus.CREATED)
async def create_card(
    payload: CardCreateRequest,
    card_service: CardServiceDep,
) -> CardDetailResponse:
    """Create a flashcard in PostgreSQL and write its Markdown file."""
    card = await card_service.create_card(
        CreateCardCommand(
            deck_id=payload.deck_id,
            name=payload.name,
            front=payload.front,
            back=payload.back,
            tags=tuple(payload.tags),
        ),
    )
    return CardDetailResponse.from_card(card)


@cards_router.get("")
async def list_cards(
    card_service: CardServiceDep,
    name: str | None = None,
    deck_id: UUID | None = None,
    deck_name: str | None = None,
    tag: str | None = None,
) -> list[CardSummaryResponse]:
    """List cards filtered by optional name, deck_id, deck_name, and tag."""
    records = await card_service.list_cards(
        CardFilter(
            name=name,
            deck_id=deck_id,
            deck_name=deck_name,
            tag=tag,
        ),
    )
    return [CardSummaryResponse.from_record(record) for record in records]


@cards_router.get("/{card_id}")
async def get_card(
    card_id: UUID,
    card_service: CardServiceDep,
) -> CardDetailResponse:
    """Fetch a single card by ID including Markdown front and back sides."""
    card = await card_service.get_card(card_id)
    return CardDetailResponse.from_card(card)


@cards_router.patch("/{card_id}")
async def update_card(
    card_id: UUID,
    payload: CardUpdateRequest,
    card_service: CardServiceDep,
) -> CardDetailResponse:
    """Update a card's metadata and/or Markdown content."""
    next_tags = None if payload.tags is None else tuple(payload.tags)
    card = await card_service.update_card(
        card_id,
        UpdateCardCommand(
            deck_id=payload.deck_id,
            name=payload.name,
            front=payload.front,
            back=payload.back,
            tags=next_tags,
        ),
    )
    return CardDetailResponse.from_card(card)


@cards_router.delete("/{card_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_card(
    card_id: UUID,
    card_service: CardServiceDep,
) -> Response:
    """Delete a card from PostgreSQL and remove its Markdown file."""
    await card_service.delete_card(card_id)
    return Response(status_code=HTTPStatus.NO_CONTENT)


@cards_router.post("/{card_id}/review")
async def review_card(
    card_id: UUID,
    payload: ReviewCreateRequest,
    review_service: ReviewServiceDep,
) -> ReviewResultResponse:
    """Submit a recall rating, reschedule via FSRS, and store a review log."""
    submission = await review_service.review_card(
        card_id,
        payload.rating,
        review_duration_ms=payload.review_duration_ms,
    )
    return ReviewResultResponse.from_submission(submission)


@cards_router.get("/{card_id}/reviews")
async def get_review_history(
    card_id: UUID,
    review_service: ReviewServiceDep,
) -> list[ReviewLogResponse]:
    """Return historical review logs for a card, newest first."""
    logs = await review_service.get_review_history(card_id)
    return [ReviewLogResponse.from_domain(log) for log in logs]
