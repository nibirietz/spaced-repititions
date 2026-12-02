FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY migrations ./migrations
COPY yoyo.ini ./
RUN uv sync --frozen --no-dev

EXPOSE 8000

CMD ["sh", "-c", "python -c 'from pathlib import Path; from spaced_repetitions.config import load_settings; from spaced_repetitions.repository.db import apply_migrations; apply_migrations(load_settings().database_url, Path(\"/app/migrations\"))' && exec uvicorn spaced_repetitions.main:app --host 0.0.0.0 --port 8000"]
