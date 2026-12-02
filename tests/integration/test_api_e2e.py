"""End-to-end integration tests for the FastAPI app with PostgreSQL 18 and disk."""

from http import HTTPStatus
from pathlib import Path

import pytest
from zapros import AsgiHandler, AsyncClient

from spaced_repetitions.config import Settings
from spaced_repetitions.main import create_app
from spaced_repetitions.repository.db import Database
from spaced_repetitions.repository.markdown_store import (
    BACK_MARKER,
    FRONT_MARKER,
)

pytestmark = pytest.mark.integration


async def test_full_api_lifecycle_with_postgres_and_markdown_files(
    postgres_url: str,
    database: Database,
    tmp_path: Path,
) -> None:
    """Full HTTP flow persists metadata in PostgreSQL and content in `.md`."""
    assert database is not None
    cards_dir = tmp_path / "cards"
    settings = Settings(
        database_url=postgres_url,
        cards_dir=cards_dir,
        fsrs_enable_fuzzing=False,
    )
    app = create_app(settings=settings)

    async with AsyncClient(
        handler=AsgiHandler(app),
        base_url="http://testserver",
    ) as client:
        initial_list = await client.get("/api/decks")
        assert initial_list.status == HTTPStatus.OK
        assert initial_list.json == []
        assert cards_dir.is_dir()

        deck_resp = await client.post(
            "/api/decks",
            json={"name": "PostgreSQL", "description": "DB internals"},
        )
        assert deck_resp.status == HTTPStatus.CREATED
        deck_id = deck_resp.json["id"]

        card_resp = await client.post(
            "/api/cards",
            json={
                "deck_id": deck_id,
                "name": "MVCC",
                "front": "What is **MVCC**?",
                "back": "Multi-Version Concurrency Control",
                "tags": ["postgres", "transactions"],
            },
        )
        assert card_resp.status == HTTPStatus.CREATED
        card = card_resp.json
        card_id = card["id"]
        card_file = cards_dir / card["file_path"]
        assert card_file.is_file()
        raw_md = card_file.read_text(encoding="utf-8")
        assert FRONT_MARKER in raw_md
        assert BACK_MARKER in raw_md
        assert "What is **MVCC**?" in raw_md

        next_resp = await client.get(f"/api/decks/{deck_id}/cards/next")
        assert next_resp.status == HTTPStatus.OK
        assert next_resp.json["id"] == card_id

        review_resp = await client.post(
            f"/api/cards/{card_id}/review",
            json={"rating": 4, "review_duration_ms": 1250},
        )
        assert review_resp.status == HTTPStatus.OK
        assert review_resp.json["card"]["schedule"]["state"] == "review"
        assert review_resp.json["review_log"]["scheduled_days"] >= 1

        after_review_next = await client.get(f"/api/decks/{deck_id}/cards/next")
        assert after_review_next.status == HTTPStatus.NO_CONTENT

        history_resp = await client.get(f"/api/cards/{card_id}/reviews")
        assert history_resp.status == HTTPStatus.OK
        assert len(history_resp.json) == 1

        stats_resp = await client.get(
            "/api/stats",
            params={"deck_id": deck_id, "days": "14", "forecast_days": "14"},
        )
        assert stats_resp.status == HTTPStatus.OK
        stats_body = stats_resp.json
        assert stats_body["total_cards"] == 1
        assert stats_body["reviews_today"] == 1
        assert stats_body["current_streak_days"] == 1
        assert stats_body["ratings"]["easy"] == 1
        assert stats_body["maturity"]["young"] == 1

        curve_resp = await client.get(
            f"/api/cards/{card_id}/forgetting-curve",
        )
        assert curve_resp.status == HTTPStatus.OK
        assert len(curve_resp.json["points"]) == 40
        assert curve_resp.json["current_retrievability"] is not None

        patch_resp = await client.patch(
            f"/api/cards/{card_id}",
            json={"back": "MVCC keeps row versions for snapshot isolation."},
        )
        assert patch_resp.status == HTTPStatus.OK
        assert "snapshot isolation" in card_file.read_text(encoding="utf-8")

        delete_deck_resp = await client.delete(f"/api/decks/{deck_id}")
        assert delete_deck_resp.status == HTTPStatus.NO_CONTENT
        assert not card_file.exists()
