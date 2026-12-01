"""Unit tests for application configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from spaced_repetitions.config import (
    DEFAULT_CARDS_DIR,
    DEFAULT_DATABASE_URL,
    DEFAULT_DESIRED_RETENTION,
    DEFAULT_MAXIMUM_INTERVAL,
    Settings,
    load_settings,
)


def test_default_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Default values are used when environment variables are absent."""
    monkeypatch.delenv("SR_DATABASE_URL", raising=False)
    monkeypatch.delenv("SR_CARDS_DIR", raising=False)
    monkeypatch.delenv("SR_FSRS_DESIRED_RETENTION", raising=False)
    monkeypatch.delenv("SR_FSRS_MAXIMUM_INTERVAL", raising=False)
    monkeypatch.delenv("SR_FSRS_ENABLE_FUZZING", raising=False)

    settings = Settings(_env_file=None)

    assert settings.database_url == DEFAULT_DATABASE_URL
    assert settings.cards_dir == DEFAULT_CARDS_DIR
    assert settings.fsrs_desired_retention == DEFAULT_DESIRED_RETENTION
    assert settings.fsrs_maximum_interval == DEFAULT_MAXIMUM_INTERVAL
    assert settings.fsrs_enable_fuzzing is True


def test_settings_from_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Environment variables with SR_ prefix override default settings."""
    custom_db = "postgresql://user:pass@db:5432/custom"
    cards_dir = tmp_path / "cards"
    monkeypatch.setenv("SR_DATABASE_URL", custom_db)
    monkeypatch.setenv("SR_CARDS_DIR", str(cards_dir))
    monkeypatch.setenv("SR_FSRS_DESIRED_RETENTION", "0.85")
    monkeypatch.setenv("SR_FSRS_MAXIMUM_INTERVAL", "365")
    monkeypatch.setenv("SR_FSRS_ENABLE_FUZZING", "false")

    settings = load_settings()

    assert settings.database_url == custom_db
    assert settings.cards_dir == cards_dir
    assert settings.fsrs_desired_retention == pytest.approx(0.85)
    assert settings.fsrs_maximum_interval == 365
    assert settings.fsrs_enable_fuzzing is False


@pytest.mark.parametrize("retention", [0.0, 1.0, -0.1, 1.5])
def test_invalid_desired_retention(retention: float) -> None:
    """Desired retention must be strictly between 0 and 1."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, fsrs_desired_retention=retention)


def test_invalid_maximum_interval() -> None:
    """Maximum interval must be at least 1 day."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, fsrs_maximum_interval=0)
