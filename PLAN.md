# План разработки: Spaced Repetitions

Поэтапный план реализации бэкенда на основе [SPEC.md](./SPEC.md).
Порядок разработки: **Инфраструктура → БД → Домен → Сервисы → Контроллер → Frontend**.

---

## Этап 0. Инфраструктура и каркас проекта

- [x] Инициализировать проект через `uv` (`pyproject.toml`, структура `src/spaced_repetitions/` и `tests/`).
- [x] Подключить зависимости:
  - основные: `fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `psycopg[binary,pool]`, `yoyo-migrations`, `fsrs`;
  - dev: `pytest`, `pytest-asyncio`, `zapros`, `testcontainers`, `ruff`, `mypy`, `wemake-python-styleguide` (`flake8`).
- [x] Настроить конфигурацию инструментов:
  - `ruff` и `mypy` (strict) в `pyproject.toml`;
  - `flake8` + `wemake-python-styleguide` в `setup.cfg`;
  - проверить совместимость всех линтеров с Python 3.14.
- [x] Добавить `docker-compose.yml` с локальным PostgreSQL и `.env.example`.
- [x] Реализовать `src/spaced_repetitions/config.py` (`Settings`: `DATABASE_URL`, `CARDS_DIR`, параметры FSRS).

---

## Этап 1. База данных и слой `repository/`

- [x] Написать начальную SQL-миграцию `migrations/0001_initial.sql` и откат `migrations/0001_initial.rollback.sql` для `yoyo-migrations`:
  - таблицы `decks`, `cards`, `review_logs`;
  - индексы `(deck_id, due_at)`, `GIN (tags)`, `(name)`, `(card_id, reviewed_at DESC)`.
- [x] Реализовать `src/spaced_repetitions/repository/db.py`:
  - управление `AsyncConnectionPool` (`psycopg_pool`);
  - контекстный менеджер транзакций.
- [x] Реализовать `src/spaced_repetitions/repository/markdown_store.py`:
  - чтение/запись/удаление `.md`-файлов по формату `<!-- card:front -->` / `<!-- card:back -->`;
  - защита от выхода за пределы `CARDS_DIR` (path traversal);
  - атомарная запись файлов.
- [x] Написать юнит-тесты для `MarkdownCardStore` (через `tmp_path`).
- [x] Реализовать PostgreSQL-репозитории на чистом SQL (`psycopg` v3 async):
  - `src/spaced_repetitions/repository/decks.py` (`PostgresDeckRepository`);
  - `src/spaced_repetitions/repository/cards.py` (`PostgresCardRepository`);
  - `src/spaced_repetitions/repository/reviews.py` (`PostgresReviewLogRepository`).

---

## Этап 2. Слой `domain/`

- [x] Реализовать `src/spaced_repetitions/domain/models.py`:
  - иммутабельные модели (`dataclass(frozen=True, slots=True)`): `Deck`, `DeckStats`, `Card`, `CardContent`, `CardSchedule`, `ReviewLog`;
  - перечисления: `CardState`, `Rating`.
- [x] Реализовать `src/spaced_repetitions/domain/exceptions.py`:
  - `DomainError`, `NotFoundError`, `ConflictError`, `StorageError`, `ValidationError`.
- [x] Описать `Protocol`-интерфейсы в `src/spaced_repetitions/domain/ports.py`:
  - `DeckRepository`, `CardRepository`, `ReviewLogRepository`, `CardContentStorage`, `Scheduler`, `UnitOfWork` / транзакционный порт.
- [x] Реализовать `src/spaced_repetitions/domain/scheduler.py`:
  - `FsrsScheduler` поверх `py-fsrs` с конвертацией между доменными моделями и структурами библиотеки.
- [x] Написать юнит-тесты для `domain/` (`tests/unit/domain/`):
  - проверка пересчёта FSRS для всех оценок (`again`, `hard`, `good`, `easy`);
  - рост интервалов, обработка lapses, детерминированность по переданному `now`.

---

## Этап 3. Слой `service/`

- [x] Реализовать `src/spaced_repetitions/service/decks.py` (`DeckService`):
  - создание, получение, список со статистикой, обновление, удаление колоды (с очисткой `.md`-файлов карточек).
- [x] Реализовать `src/spaced_repetitions/service/cards.py` (`CardService`):
  - CRUD карточек и фильтрация (`name`, `deck_id`, `deck_name`, `tag`);
  - гарантия консистентности PostgreSQL и `.md`-файлов:
    - создание: запись `.md` → вставка в БД (при ошибке БД — удаление файла);
    - обновление: резервная копия `.md` → обновление `.md` → обновление в БД (при ошибке БД — откат файла);
    - удаление: удаление в БД → удаление `.md`-файла.
- [x] Реализовать `src/spaced_repetitions/service/review.py` (`ReviewService`):
  - `get_next_card(deck_id, now)` — выбор ближайшей просроченной/готовой карточки (`due_at <= now`, `ORDER BY due_at ASC`) и загрузка контента из `.md`;
  - `review_card(card_id, rating, review_duration_ms, now)` — пересчёт через `Scheduler`, сохранение обновлённого расписания и `ReviewLog` в одной транзакции;
  - `get_review_history(card_id)` — история повторений карточки.
- [x] Написать юнит-тесты для всех сервисов (`tests/unit/service/`) на in-memory фейках:
  - позитивные сценарии;
  - граничные случаи и ошибки (дубликат колоды, несуществующая карточка/колода, откат `.md` при ошибке БД, отсутствие due-карточек).

---

## Этап 4. Слой `api/` и сквозная проверка

- [x] Реализовать `src/spaced_repetitions/api/schemas.py` — Pydantic v2 DTO для всех запросов и ответов.
- [x] Реализовать `src/spaced_repetitions/api/errors.py` — обработчики доменных исключений (`404`, `409`, `422`, `500`).
- [x] Реализовать `src/spaced_repetitions/api/dependencies.py` — FastAPI DI (пул БД, хранилище, планировщик, сервисы).
- [x] Реализовать `src/spaced_repetitions/api/router.py` — все эндпоинты из [SPEC.md](./SPEC.md):
  - `/api/decks` (`POST`, `GET`, `GET /{id}`, `PATCH /{id}`, `DELETE /{id}`, `GET /{id}/cards`, `GET /{id}/cards/next`);
  - `/api/cards` (`POST`, `GET`, `GET /{id}`, `PATCH /{id}`, `DELETE /{id}`, `POST /{id}/review`, `GET /{id}/reviews`).
- [x] Реализовать `src/spaced_repetitions/main.py` — фабрика приложения + `lifespan` (инициализация пула соединений и директории `CARDS_DIR`).
- [x] Написать юнит-тесты API-слоя (`tests/unit/api/`) через `zapros` (`AsyncClient` + `AsgiHandler`).
- [x] Написать интеграционные тесты (`tests/integration/`) для PostgreSQL-репозиториев и миграций через `testcontainers` (`postgres:18-alpine`).
- [x] Поднять PostgreSQL 18 в Docker, применить миграции `yoyo`, прогнать весь набор тестов и smoke-тест API.

---

## Этап 5. Frontend (Vanilla HTML/CSS/ES-JS, оффлайн)

- [x] Выбрать стек фронтенда и обновить [SPEC.md](./SPEC.md).
- [x] Подключить локальные оффлайн-библиотеки в `src/spaced_repetitions/static/vendor/` (`marked`, `DOMPurify`, `highlight.js`, `KaTeX` + шрифты).
- [x] Подключить раздачу статики (`/static/`) и `index.html` (`GET /`) в `src/spaced_repetitions/main.py` (+ юнит-тест).
- [x] Реализовать дизайн-систему (светлая/тёмная тема с переключателем и системным дефолтом, адаптивная вёрстка, стили Markdown/кода/формул).
- [x] Реализовать клиент REST API (`static/js/api.js`) и безопасный Markdown+код+LaTeX рендерер (`static/js/markdown.js`).
- [x] Реализовать экраны:
  - управление колодами (список со статистикой `total_cards` / `due_cards`, создание, редактирование, удаление);
  - список и поиск карточек (фильтры по имени, колоде, тегу) + просмотр истории повторений;
  - редактор карточки (`name`, `deck`, `tags`, `front`/`back` с живым предпросмотром Markdown, кода и LaTeX);
  - экран повторения FSRS (показ вопроса → «Показать ответ» по `Space` → оценки `1`–`4` Again/Hard/Good/Easy, автозамер длительности ответа, экран завершения сессии при `204`).
- [x] Проверить фронтенд вживую против локального FastAPI + PostgreSQL 18 (включая рендер кода и LaTeX и оффлайн-режим) и прогнать все проверки.

---

## Этап 6. Статистика и графики

- [x] Добавить доменные модели и порт `StatsRepository` (`domain/stats.py`, `domain/ports.py`).
- [x] Реализовать `PostgresStatsRepository` (`repository/stats.py`) и `StatsService` (`service/stats.py`):
  - серия дней подряд (streak), активность по дням, прогноз повторений, распределение оценок, реальный Retention % и зрелость карточек (`Новые`, `Изучение`, `Молодые`, `Зрелые`, `Переобучение`).
- [x] Реализовать `GET /api/stats` с фильтрами `deck_id`, `days`, `forecast_days`.
- [x] Добавить вкладку «Статистика» (`#/stats`) и оффлайн SVG-графики (`static/js/charts.js`, `static/js/views/stats.js`) с фильтром по колоде и периоду (`14` / `30` / `90` дней).
- [x] Написать юнит- и E2E-тесты и прогнать все проверки (включая `Biome`).

---

## Этап 7. Контейнеризация (Docker Compose) и `.env`

- [x] Зафиксировать схему Docker-запуска в [SPEC.md](./SPEC.md) и [PLAN.md](./PLAN.md).
- [x] Добавить `.dockerignore` и `Dockerfile` (`python:3.14-slim` + `uv`, установка prod-зависимостей, автоприменение миграций `yoyo` и запуск `uvicorn`).
- [x] Добавить сервис `app` в `docker-compose.yml` (`depends_on: postgres (healthy)`, порт `${APP_PORT:-8000}:8000`, bind-mount `./data/cards:/app/data/cards`, подключение к `postgres:5432`).
- [x] Обновить `.env.example` (добавить `APP_PORT`) и создать рабочий локальный `.env` (не отслеживается git).
- [x] Собрать и поднять стек через `docker compose up -d --build --wait`, проверить живую работу `/` и `/api/*` в контейнере и прогнать проверки.

---

## Этап 8. Кривая забывания для карточки (FSRS)

- [x] Обсудить вариант визуализации и обновить [SPEC.md](./SPEC.md) и [PLAN.md](./PLAN.md).
- [x] Добавить модели `ForgettingCurvePoint` и `ForgettingCurve` (`domain/review.py`) и метод `get_retrievability(schedule, at)` + свойство `desired_retention` в `Scheduler` / `FsrsScheduler` (`domain/ports.py`, `domain/scheduler.py`).
- [x] Реализовать `ReviewService.get_forgetting_curve(card_id, now)` (`service/review.py`): расчёт точек $R(t)$ от `last_review_at` до горизонта (покрывающего `3×S`, «Сейчас» и `due_at`) с корректной обработкой новых карточек.
- [x] Добавить эндпоинт `GET /api/cards/{card_id}/forgetting-curve` и Pydantic-схемы (`api/stats_router.py`, `api/review_schemas.py`, `api/schemas.py`).
- [x] Реализовать оффлайн SVG-график кривой забывания (`static/js/charts.js`): кривая $R(t)$, линия порога `desired_retention`, маркеры «Сейчас» и `due_at`, мини-карточки `R / S / D`, наведение с подсказкой; встроить в модалку «История» (`static/js/views/cards.js`) и добавить быстрый просмотр на экране повторения (`static/js/views/review.js`).
- [x] Написать юнит- и E2E-тесты (`domain`, `service`, `api`, `integration`) и прогнать все проверки (`pytest`, `ruff`, `mypy`, `flake8`, `biome`).

---

## Этап 9. Расширение для Firefox (`firefox-extension/`)

- [x] Обсудить архитектуру, источник перевода, UX и обновить [SPEC.md](./SPEC.md) и [PLAN.md](./PLAN.md).
- [x] Создать каркас расширения Manifest V3: `firefox-extension/manifest.json`, иконку `icons/icon.svg`, права (`contextMenus`, `storage`, `activeTab`, `host_permissions`), команду хоткея `Alt+T`.
- [x] Реализовать чистые модули и покрыть их юнит-тестами (`node --test`):
  - `src/translator.mjs` — перевод через Google Translate endpoint + fallback на MyMemory с извлечением альтернатив;
  - `src/card_builder.mjs` — извлечение контекстного предложения и сборка Markdown-полей `front`/`back`/`tags` для `POST /api/cards`.
- [x] Реализовать `src/background.js`: контекстное меню ПКМ, обработка хоткея `Alt+T`, запросы перевода и общение с локальным FastAPI (`GET /api/decks`, `POST /api/cards`).
- [x] Реализовать `src/content.js`: получение выделения и контекста, всплывающий попап в Shadow DOM (светлая/тёмная тема, редактирование перевода, чипы альтернатив, выбор колоды, теги, галочка контекста, `Enter`/`Esc`).
- [x] Реализовать окно настроек (`src/popup.html`, `src/popup.css`, `src/popup.js`): URL сервера, проверка связи, колода/языки/теги по умолчанию.
- [x] Подключить `firefox-extension/` в `biome.json`, написать инструкцию по установке в `firefox-extension/README.md` и прогнать все проверки (`node --test`, `biome`, `pytest`, `ruff`, `mypy`, `flake8`).

---

## Идеи на будущее (бэклог)

- *(пока пусто)*

---

## Критерии приёмки и проверки

На каждом этапе и перед завершением должны проходить:

```bash
uv run pytest tests/unit
uv run pytest tests/integration
uv run ruff check .
uv run mypy src tests
uv run flake8 src
npx --yes @biomejs/biome check src/spaced_repetitions/static firefox-extension
node --test firefox-extension/tests/*.test.mjs
```
