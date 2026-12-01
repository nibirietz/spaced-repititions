"""Application configuration loaded from environment variables."""

from pathlib import Path
from typing import Final

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DATABASE_URL: Final[str] = (
    "postgresql://sr_user:sr_password@localhost:5432/spaced_repetitions"
)
DEFAULT_CARDS_DIR: Final[Path] = Path("data/cards")
DEFAULT_DESIRED_RETENTION: Final[float] = 0.9
DEFAULT_MAXIMUM_INTERVAL: Final[int] = 36500
MIN_DESIRED_RETENTION: Final[int] = 0
MAX_DESIRED_RETENTION: Final[int] = 1
MIN_MAXIMUM_INTERVAL: Final[int] = 1


class Settings(BaseSettings):
    """Runtime settings for the spaced repetitions backend."""

    model_config = SettingsConfigDict(
        env_prefix="SR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(default=DEFAULT_DATABASE_URL)
    cards_dir: Path = Field(default=DEFAULT_CARDS_DIR)
    fsrs_desired_retention: float = Field(
        default=DEFAULT_DESIRED_RETENTION,
        gt=MIN_DESIRED_RETENTION,
        lt=MAX_DESIRED_RETENTION,
    )
    fsrs_maximum_interval: int = Field(
        default=DEFAULT_MAXIMUM_INTERVAL,
        ge=MIN_MAXIMUM_INTERVAL,
    )
    fsrs_enable_fuzzing: bool = Field(default=True)


def load_settings() -> Settings:
    """Create a fresh settings instance from the current environment."""
    return Settings()
