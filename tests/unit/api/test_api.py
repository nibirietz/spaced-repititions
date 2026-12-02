"""Unit tests for all HTTP API endpoints using zapros AsyncClient + AsgiHandler."""

from http import HTTPStatus
from uuid import uuid4

from fastapi import FastAPI
from zapros import AsgiHandler, AsyncClient

from spaced_repetitions.api.dependencies import AppContainer
from spaced_repetitions.domain.exceptions import StorageError
from spaced_repetitions.domain.scheduler import FsrsScheduler
from spaced_repetitions.main import create_app
from spaced_repetitions.service.cards import CardService
from spaced_repetitions.service.decks import DeckService
from spaced_repetitions.service.review import ReviewService
from spaced_repetitions.service.stats import StatsService
from tests.unit.service.fakes import FakeUnitOfWorkFactory, InMemoryCardStorage


def _build_test_app() -> tuple[
    FastAPI,
    FakeUnitOfWorkFactory,
    InMemoryCardStorage,
]:
    uow_factory = FakeUnitOfWorkFactory()
    storage = InMemoryCardStorage()
    scheduler = FsrsScheduler(enable_fuzzing=False)
    container = AppContainer(
        database=None,
        storage=storage,
        deck_service=DeckService(uow_factory, storage),
        card_service=CardService(uow_factory, storage, scheduler),
        review_service=ReviewService(uow_factory, storage, scheduler),
        stats_service=StatsService(uow_factory),
    )
    app = create_app(container=container)
    return app, uow_factory, storage


async def test_decks_crud_and_stats_flow() -> None:
    """Decks endpoints support create, list with stats, get, patch, delete."""
    app, _, _ = _build_test_app()

    async with AsyncClient(
        handler=AsgiHandler(app),
        base_url="http://testserver",
    ) as client:
        create_resp = await client.post(
            "/api/decks",
            json={"name": "Python", "description": "Core language"},
        )
        assert create_resp.status == HTTPStatus.CREATED
        deck = create_resp.json
        deck_id = deck["id"]
        assert deck["name"] == "Python"
        assert deck["description"] == "Core language"

        get_resp = await client.get(f"/api/decks/{deck_id}")
        assert get_resp.status == HTTPStatus.OK
        assert get_resp.json == deck

        list_resp = await client.get("/api/decks")
        assert list_resp.status == HTTPStatus.OK
        assert len(list_resp.json) == 1
        assert list_resp.json[0]["id"] == deck_id
        assert list_resp.json[0]["total_cards"] == 0
        assert list_resp.json[0]["due_cards"] == 0

        patch_resp = await client.patch(
            f"/api/decks/{deck_id}",
            json={"name": "Python 3.14"},
        )
        assert patch_resp.status == HTTPStatus.OK
        assert patch_resp.json["name"] == "Python 3.14"
        assert patch_resp.json["description"] == "Core language"

        delete_resp = await client.delete(f"/api/decks/{deck_id}")
        assert delete_resp.status == HTTPStatus.NO_CONTENT

        missing_resp = await client.get(f"/api/decks/{deck_id}")
        assert missing_resp.status == HTTPStatus.NOT_FOUND


async def test_decks_error_responses() -> None:
    """Deck endpoints map domain and Pydantic errors to 404, 409, and 422."""
    app, _, _ = _build_test_app()

    async with AsyncClient(
        handler=AsgiHandler(app),
        base_url="http://testserver",
    ) as client:
        first = await client.post("/api/decks", json={"name": "Unique"})
        assert first.status == HTTPStatus.CREATED

        duplicate = await client.post("/api/decks", json={"name": "Unique"})
        assert duplicate.status == HTTPStatus.CONFLICT
        assert "already exists" in duplicate.json["detail"]

        blank = await client.post("/api/decks", json={"name": "   "})
        assert blank.status == HTTPStatus.UNPROCESSABLE_CONTENT

        extra_field = await client.post(
            "/api/decks",
            json={"name": "Valid", "unknown": "boom"},
        )
        assert extra_field.status == HTTPStatus.UNPROCESSABLE_CONTENT

        not_found = await client.get(f"/api/decks/{uuid4()}")
        assert not_found.status == HTTPStatus.NOT_FOUND


async def test_cards_crud_and_filtering() -> None:
    """Cards endpoints support CRUD, filters, deck listing, and deck move."""
    app, _, storage = _build_test_app()

    async with AsyncClient(
        handler=AsgiHandler(app),
        base_url="http://testserver",
    ) as client:
        py_deck = (await client.post("/api/decks", json={"name": "Python"})).json
        sql_deck = (await client.post("/api/decks", json={"name": "SQL"})).json

        c1_resp = await client.post(
            "/api/cards",
            json={
                "deck_id": py_deck["id"],
                "name": "GIL",
                "front": "What is GIL?",
                "back": "Global Interpreter Lock",
                "tags": ["core", "concurrency"],
            },
        )
        assert c1_resp.status == HTTPStatus.CREATED
        c1 = c1_resp.json
        assert c1["front"] == "What is GIL?"
        assert c1["back"] == "Global Interpreter Lock"
        assert c1["tags"] == ["core", "concurrency"]
        assert c1["schedule"]["state"] == "learning"

        c2_resp = await client.post(
            "/api/cards",
            json={
                "deck_id": sql_deck["id"],
                "name": "GIN Index",
                "front": "What is GIN?",
                "back": "Generalized Inverted Index",
                "tags": ["indexes"],
            },
        )
        assert c2_resp.status == HTTPStatus.CREATED
        c2 = c2_resp.json

        detail_resp = await client.get(f"/api/cards/{c1['id']}")
        assert detail_resp.status == HTTPStatus.OK
        assert detail_resp.json == c1

        by_name = await client.get("/api/cards", params={"name": "index"})
        assert by_name.status == HTTPStatus.OK
        assert [card["id"] for card in by_name.json] == [c2["id"]]

        by_deck_name = await client.get(
            "/api/cards",
            params={"deck_name": "Python"},
        )
        assert [card["id"] for card in by_deck_name.json] == [c1["id"]]

        by_tag = await client.get("/api/cards", params={"tag": "concurrency"})
        assert [card["id"] for card in by_tag.json] == [c1["id"]]

        deck_cards = await client.get(f"/api/decks/{py_deck['id']}/cards")
        assert deck_cards.status == HTTPStatus.OK
        assert [card["id"] for card in deck_cards.json] == [c1["id"]]

        patch_resp = await client.patch(
            f"/api/cards/{c1['id']}",
            json={
                "deck_id": sql_deck["id"],
                "name": "GIL Updated",
                "back": "Updated answer",
            },
        )
        assert patch_resp.status == HTTPStatus.OK
        assert patch_resp.json["deck_id"] == sql_deck["id"]
        assert patch_resp.json["name"] == "GIL Updated"
        assert patch_resp.json["back"] == "Updated answer"
        assert patch_resp.json["front"] == "What is GIL?"
        assert c1["file_path"] not in storage.files

        delete_resp = await client.delete(f"/api/cards/{c1['id']}")
        assert delete_resp.status == HTTPStatus.NO_CONTENT
        assert (
            await client.get(f"/api/cards/{c1['id']}")
        ).status == HTTPStatus.NOT_FOUND


async def test_review_flow_next_review_history_and_no_content() -> None:
    """FSRS endpoints serve next due card, submit review, and return history."""
    app, _, _ = _build_test_app()

    async with AsyncClient(
        handler=AsgiHandler(app),
        base_url="http://testserver",
    ) as client:
        deck = (await client.post("/api/decks", json={"name": "FSRS"})).json
        card = (
            await client.post(
                "/api/cards",
                json={
                    "deck_id": deck["id"],
                    "name": "Stability",
                    "front": "Define S in FSRS",
                    "back": "Days for retrievability to drop to 90%",
                },
            )
        ).json

        next_resp = await client.get(f"/api/decks/{deck['id']}/cards/next")
        assert next_resp.status == HTTPStatus.OK
        assert next_resp.json["id"] == card["id"]
        assert next_resp.json["front"] == "Define S in FSRS"

        review_resp = await client.post(
            f"/api/cards/{card['id']}/review",
            json={"rating": 4, "review_duration_ms": 1800},
        )
        assert review_resp.status == HTTPStatus.OK
        review_body = review_resp.json
        assert review_body["card"]["schedule"]["state"] == "review"
        assert review_body["card"]["schedule"]["reps"] == 1
        assert review_body["review_log"]["rating"] == 4
        assert review_body["review_log"]["review_duration_ms"] == 1800
        assert review_body["review_log"]["scheduled_days"] >= 1

        no_due_resp = await client.get(f"/api/decks/{deck['id']}/cards/next")
        assert no_due_resp.status == HTTPStatus.NO_CONTENT

        history_resp = await client.get(f"/api/cards/{card['id']}/reviews")
        assert history_resp.status == HTTPStatus.OK
        assert history_resp.json == [review_body["review_log"]]


async def test_card_review_and_storage_error_mapping() -> None:
    """Validation, missing entity, and storage failures map to 422, 404, 500."""
    app, _, storage = _build_test_app()

    async with AsyncClient(
        handler=AsgiHandler(app),
        base_url="http://testserver",
    ) as client:
        deck = (await client.post("/api/decks", json={"name": "Errors"})).json

        invalid_rating = await client.post(
            f"/api/cards/{uuid4()}/review",
            json={"rating": 99},
        )
        assert invalid_rating.status == HTTPStatus.UNPROCESSABLE_CONTENT

        negative_duration = await client.post(
            f"/api/cards/{uuid4()}/review",
            json={"rating": 3, "review_duration_ms": -10},
        )
        assert negative_duration.status == HTTPStatus.UNPROCESSABLE_CONTENT

        missing_review = await client.post(
            f"/api/cards/{uuid4()}/review",
            json={"rating": 3},
        )
        assert missing_review.status == HTTPStatus.NOT_FOUND

        missing_history = await client.get(f"/api/cards/{uuid4()}/reviews")
        assert missing_history.status == HTTPStatus.NOT_FOUND

        missing_deck_next = await client.get(
            f"/api/decks/{uuid4()}/cards/next",
        )
        assert missing_deck_next.status == HTTPStatus.NOT_FOUND

        storage.write_error = StorageError("disk full")
        storage_fail = await client.post(
            "/api/cards",
            json={
                "deck_id": deck["id"],
                "name": "Disk Fail",
                "front": "Q",
                "back": "A",
            },
        )
        assert storage_fail.status == HTTPStatus.INTERNAL_SERVER_ERROR
        assert storage_fail.json["detail"] == "disk full"


async def test_frontend_index_and_offline_static_assets_are_served() -> None:
    """FastAPI serves index.html and all local offline frontend assets."""
    app, _, _ = _build_test_app()

    async with AsyncClient(
        handler=AsgiHandler(app),
        base_url="http://testserver",
    ) as client:
        index_resp = await client.get("/")
        assert index_resp.status == HTTPStatus.OK
        assert "Spaced Repetitions" in index_resp.text
        assert "https://" not in index_resp.text

        asset_paths = (
            "/static/css/styles.css",
            "/static/js/app.js",
            "/static/js/api.js",
            "/static/js/charts.js",
            "/static/js/markdown.js",
            "/static/js/ui.js",
            "/static/js/views/decks.js",
            "/static/js/views/cards.js",
            "/static/js/views/editor.js",
            "/static/js/views/review.js",
            "/static/js/views/stats.js",
            "/static/vendor/marked.umd.js",
            "/static/vendor/purify.min.js",
            "/static/vendor/hljs/highlight.min.js",
            "/static/vendor/hljs/github.min.css",
            "/static/vendor/hljs/github-dark.min.css",
            "/static/vendor/katex/katex.min.js",
            "/static/vendor/katex/katex.min.css",
        )
        for asset_path in asset_paths:
            resp = await client.get(asset_path)
            assert resp.status == HTTPStatus.OK, f"Missing asset: {asset_path}"


async def test_stats_endpoint_returns_overview_and_validates_params() -> None:
    """GET /api/stats returns aggregated metrics and handles deck/window filters."""
    app, _, _ = _build_test_app()

    async with AsyncClient(
        handler=AsgiHandler(app),
        base_url="http://testserver",
    ) as client:
        deck = (await client.post("/api/decks", json={"name": "Math"})).json
        card = (
            await client.post(
                "/api/cards",
                json={
                    "deck_id": deck["id"],
                    "name": "Integral",
                    "front": "$\\int x dx$",
                    "back": "$x^2 / 2 + C$",
                },
            )
        ).json
        await client.post(
            f"/api/cards/{card['id']}/review",
            json={"rating": 4, "review_duration_ms": 1200},
        )

        stats_resp = await client.get(
            "/api/stats",
            params={"deck_id": deck["id"], "days": "14", "forecast_days": "14"},
        )
        assert stats_resp.status == HTTPStatus.OK
        body = stats_resp.json
        assert body["total_cards"] == 1
        assert body["reviews_today"] == 1
        assert body["current_streak_days"] == 1
        assert body["ratings"]["easy"] == 1
        assert len(body["daily_reviews"]) == 14
        assert len(body["forecast"]) == 14

        bad_days = await client.get("/api/stats", params={"days": "0"})
        assert bad_days.status == HTTPStatus.UNPROCESSABLE_CONTENT

        missing_deck = await client.get(
            "/api/stats",
            params={"deck_id": str(uuid4())},
        )
        assert missing_deck.status == HTTPStatus.NOT_FOUND


async def test_forgetting_curve_endpoint() -> None:
    """GET /api/cards/{id}/forgetting-curve returns curve points and validates."""
    app, _, _ = _build_test_app()

    async with AsyncClient(
        handler=AsgiHandler(app),
        base_url="http://testserver",
    ) as client:
        deck = (await client.post("/api/decks", json={"name": "Vocab"})).json
        card = (
            await client.post(
                "/api/cards",
                json={
                    "deck_id": deck["id"],
                    "name": "Ephemeral",
                    "front": "ephemeral",
                    "back": "lasting for a very short time",
                },
            )
        ).json

        before_resp = await client.get(
            f"/api/cards/{card['id']}/forgetting-curve",
        )
        assert before_resp.status == HTTPStatus.OK
        assert before_resp.json["points"] == []
        assert before_resp.json["current_retrievability"] is None

        await client.post(
            f"/api/cards/{card['id']}/review",
            json={"rating": 4},
        )

        after_resp = await client.get(
            f"/api/cards/{card['id']}/forgetting-curve",
            params={"points": "25"},
        )
        assert after_resp.status == HTTPStatus.OK
        body = after_resp.json
        assert len(body["points"]) == 25
        assert body["stability"] is not None
        assert body["difficulty"] is not None
        assert body["current_retrievability"] is not None
        assert body["desired_retention"] == 0.9

        bad_points = await client.get(
            f"/api/cards/{card['id']}/forgetting-curve",
            params={"points": "1"},
        )
        assert bad_points.status == HTTPStatus.UNPROCESSABLE_CONTENT

        missing_card = await client.get(
            f"/api/cards/{uuid4()}/forgetting-curve",
        )
        assert missing_card.status == HTTPStatus.NOT_FOUND
