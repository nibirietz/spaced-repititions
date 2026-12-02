# Spaced Repetitions — Спецификация

Локальный сайт для интервального повторения карточек по алгоритму **FSRS**.

## Технологии

### Backend
- **Python** 3.14+ (управление зависимостями через `uv`)
- **FastAPI** + **Pydantic v2** (`pydantic-settings`)
- **PostgreSQL 18** (локально через `docker-compose.yml`)
- **psycopg** v3 (async + `psycopg_pool`, чистый SQL без ORM)
- **yoyo-migrations** (SQL-миграции)
- **fsrs** (`py-fsrs`) — алгоритм интервального повторения

### Инфраструктура и запуск
- **Docker Compose** (`Dockerfile` + `docker-compose.yml` + `.env`):
  - `postgres` — PostgreSQL 18 (`postgres:18-alpine`, том `postgres_data`, `healthcheck`);
  - `app` — Python 3.14-slim + `uv`, при старте автоматически применяет SQL-миграции `yoyo` и запускает `uvicorn` на порту `8000` (`${APP_PORT:-8000}:8000`), монтирует `./data/cards:/app/data/cards` для хранения `.md`-файлов на хосте.

### Качество кода и тестирование
- **ruff**
- **mypy** (strict)
- **wemake-python-styleguide** (`flake8`)
- **Biome** (`biome.json`) — линтинг и форматирование JS/CSS/HTML фронтенда (исключая `vendor/`)
- **pytest** + **pytest-asyncio** + **zapros** + **testcontainers**

### Frontend
- **Vanilla HTML5 + CSS3 + модульный ES-JS** (без `npm`, сборщиков и фреймворков) — статика раздаётся напрямую из FastAPI (`/` и `/static/`), работает через существующий REST API (`/api/*`).
- **Полностью оффлайн** (без внешних CDN; все библиотеки локально в `src/spaced_repetitions/static/vendor/`):
  - **marked** — рендеринг Markdown;
  - **DOMPurify** — санитайзинг HTML;
  - **highlight.js** — подсветка синтаксиса кода;
  - **KaTeX** — математические формулы LaTeX (`$...$` и `$$...$$`).
- **UX**: светлая и тёмная тема с переключателем (по умолчанию как в ОС), горячие клавиши на экране повторения (`Space` — показать ответ, `1`–`4` — оценки FSRS), live-предпросмотр Markdown в редакторе карточек.

### Firefox-расширение (`firefox-extension/`)
- **Manifest V3** (чистый HTML/CSS/JS без сборки и `node_modules`, проверка через Biome + юнит-тесты на `node --test`).
- **Перевод напрямую из плагина** (из `background.js`): бесплатный Google Translate endpoint (`translate.googleapis.com`) с автоматическим fallback на MyMemory (`api.mymemory.translated.net`) — без API-ключей и изменений на бэкенде.
- **Вызов перевода**: только через контекстное меню (правый клик по выделенному слову/фразе) и настраиваемую горячую клавишу (`Alt+T` через `commands`), чтобы не мешать обычному выделению текста.
- **Интерактивный попап на странице (Shadow DOM)**:
  - показывает выделенный текст, основной перевод (редактируемое поле) и альтернативные варианты перевода (клик подставляет вариант);
  - выбор колоды (`GET /api/decks`, запоминается последняя/дефолтная колода), поле тегов;
  - галочка **«Добавить контекстное предложение»** (автоматически извлекает предложение со страницы с выделением слова `**жирным**` и ссылкой на источник);
  - сохранение в локальный бэкенд через `POST /api/cards` по кнопке или `Enter` (`Esc` — закрыть).
- **Окно настроек (`popup`)**: URL локального сервера (`http://127.0.0.1:8000`), проверка связи, колода по умолчанию, языки (`auto → ru`), теги по умолчанию и галочка контекста.

---

## Хранение данных

Используется гибридное хранение:

1. **Контент карточек — `.md`-файлы на диске** (для простого экспорта, резервного копирования и портативности):
   - Директория хранения задаётся через настройку `CARDS_DIR`.
   - Путь к файлу: `<CARDS_DIR>/<deck_id>/<card_id>.md` (использование UUID защищает от поломки путей при переименовании колод и карточек).
   - Формат файла использует HTML-комментарии как маркеры секций, чтобы не конфликтовать с Markdown-разделителем `---` внутри текста карточки:

```markdown
<!-- card:front -->
Вопрос в формате Markdown...

<!-- card:back -->
Ответ в формате Markdown...
```

2. **Метаданные, расписание FSRS и история повторений — PostgreSQL:**
   - В БД хранятся колоды, метаданные карточек, относительный `file_path`, теги, параметры алгоритма FSRS и логи повторений.
   - Согласованность между PostgreSQL и `.md`-файлами обеспечивается в слое `service/` (откат/удаление файла при ошибке записи в БД).

---

## Архитектура

Соблюдается слоистая архитектура с направлением зависимостей к домену (`api` → `service` → `domain` ← `repository`). Обязательно наличие юнит-тестов для проверки бизнес-логики.

```text
migrations/
├── 0001_initial.sql
└── 0001_initial.rollback.sql
src/
└── spaced_repetitions/
    ├── config.py
    ├── main.py
    ├── domain/
    │   ├── models.py          # Доменные сущности и value objects
    │   ├── stats.py           # Модели и порт статистики
    │   ├── exceptions.py      # Доменные исключения
    │   ├── ports.py           # Protocol-интерфейсы репозиториев, хранилища и планировщика
    │   └── scheduler.py       # FsrsScheduler (обёртка над py-fsrs)
    ├── repository/
    │   ├── db.py              # AsyncConnectionPool и управление транзакциями
    │   ├── decks.py           # PostgresDeckRepository
    │   ├── cards.py           # PostgresCardRepository
    │   ├── reviews.py         # PostgresReviewLogRepository
    │   ├── stats.py           # PostgresStatsRepository (SQL-агрегации)
    │   ├── uow.py             # PostgresUnitOfWork / Factory
    │   └── markdown_store.py  # Чтение/запись/удаление .md-файлов
    ├── service/
    │   ├── decks.py           # DeckService
    │   ├── cards.py           # CardService (координация PG + .md)
    │   ├── review.py          # ReviewService (выдача следующей карточки, FSRS, лог)
    │   └── stats.py           # StatsService (streak, retention, прогноз, зрелость)
    ├── api/
    │   ├── schemas.py         # Pydantic-схемы запросов и ответов
    │   ├── dependencies.py    # FastAPI DI
    │   ├── errors.py          # Маппинг доменных исключений в HTTP-коды
    │   └── router.py          # HTTP-роуты (decks, cards, stats)
    └── static/                # Frontend (HTML/CSS/ES-JS + локальные vendor-библиотеки)
        ├── index.html
        ├── css/
        ├── js/                # api.js, markdown.js, charts.js, ui.js, views/
        └── vendor/            # marked, DOMPurify, highlight.js, KaTeX (оффлайн)
firefox-extension/             # Плагин для Firefox (Manifest V3, без сборки)
├── manifest.json
├── icons/
├── src/                       # background.js, content.js, translator.mjs, card_builder.mjs, settings.mjs, popup.*
└── tests/                     # Юнит-тесты чистых модулей (node --test)
tests/
├── unit/
│   ├── domain/
│   ├── repository/
│   ├── service/
│   └── api/
└── integration/
```

---

## Доменные модели

### Колода (`Deck`)
- `id: UUID`
- `name: str` (уникальное)
- `description: str`
- `created_at: datetime`
- `updated_at: datetime`

### Карточка (`Card`)
- `id: UUID`
- `deck_id: UUID`
- `name: str`
- `file_path: str`
- `content: CardContent` (`front: str`, `back: str` — загружаются из `.md`)
- `tags: tuple[str, ...]`
- `schedule: CardSchedule` (состояние FSRS):
  - `state: CardState` (`learning` | `review` | `relearning`)
  - `step: int | None`
  - `stability: float | None`
  - `difficulty: float | None`
  - `due_at: datetime`
  - `last_review_at: datetime | None`
  - `reps: int`
  - `lapses: int`
- `created_at: datetime`
- `updated_at: datetime`

### Запись повторения (`ReviewLog`)
- `id: UUID`
- `card_id: UUID`
- `rating: Rating` (`1=again`, `2=hard`, `3=good`, `4=easy`)
- `reviewed_at: datetime`
- `state_before: CardState`
- `stability_before: float | None`
- `difficulty_before: float | None`
- `scheduled_days: int`
- `review_duration_ms: int | None`

---

## Схема БД (PostgreSQL)

- **`decks`**: `id (PK)`, `name (UNIQUE)`, `description`, `created_at`, `updated_at`.
- **`cards`**: `id (PK)`, `deck_id (FK -> decks.id ON DELETE CASCADE)`, `name`, `file_path (UNIQUE)`, `tags (TEXT[])`, `state`, `step`, `stability`, `difficulty`, `due_at`, `last_review_at`, `reps`, `lapses`, `created_at`, `updated_at`.
- **`review_logs`**: `id (PK)`, `card_id (FK -> cards.id ON DELETE CASCADE)`, `rating`, `reviewed_at`, `state_before`, `stability_before`, `difficulty_before`, `scheduled_days`, `review_duration_ms`.

Индексы:
- `(deck_id, due_at)` на `cards` — выбор следующей карточки к повторению;
- `GIN (tags)` на `cards` — фильтрация по тегам;
- `(name)` на `cards` — поиск по имени;
- `(card_id, reviewed_at DESC)` на `review_logs` — история повторений.

---

## Роуты API

### Колоды
- `POST /api/decks` — создать колоду
- `GET /api/decks` — список всех колод (со статистикой по карточкам)
- `GET /api/decks/{deck_id}` — получить колоду по ID
- `PATCH /api/decks/{deck_id}` — обновить колоду
- `DELETE /api/decks/{deck_id}` — удалить колоду (включая `.md`-файлы её карточек)

### Карточки
- `POST /api/cards` — создать карточку (`deck_id`, `name`, `front`, `back`, `tags`)
- `GET /api/cards` — получить карточки с опциональными фильтрами: `name`, `deck_id`, `deck_name`, `tag`
- `GET /api/cards/{card_id}` — получить карточку с конкретным ID (включая `front` и `back`)
- `PATCH /api/cards/{card_id}` — обновить карточку
- `DELETE /api/cards/{card_id}` — удалить карточку (из БД и с диска)
- `GET /api/decks/{deck_id}/cards` — все карточки определённой колоды

### Интервальное повторение (FSRS)
- `GET /api/decks/{deck_id}/cards/next` — следующая карточка к повторению (`due_at <= now()`, сортировка по `due_at ASC`; `204 No Content`, если на текущий момент карточек нет)
- `POST /api/cards/{card_id}/review` — зафиксировать оценку повторения (`rating`, опционально `review_duration_ms`), пересчитать расписание по FSRS и сохранить запись в `review_logs`
- `GET /api/cards/{card_id}/reviews` — история повторений карточки
- `GET /api/cards/{card_id}/forgetting-curve` — текущая кривая забывания FSRS-6 для конкретной карточки (от последнего повторения вперёд: точки $R(t)$, текущая вероятность вспомнить $R(\text{now})$, порог `desired_retention`, `stability`, `difficulty`, смещения для «Сейчас» и `due_at`)

### Статистика
- `GET /api/stats` — аналитика и данные для графиков (опциональные параметры `deck_id`, `days`, `forecast_days`): серия дней (streak), активность по дням, прогноз повторений, распределение оценок и реальный retention, распределение карточек по состояниям/зрелости

---

## Порядок реализации

1. Инфраструктура (`pyproject.toml`, линтеры, `docker-compose.yml`, `config.py`)
2. Слой БД и файлового хранилища (`migrations/`, `repository/`)
3. Слой домена и FSRS (`domain/`) + юнит-тесты
4. Слой сервисов (`service/`) + юнит-тесты
5. Слой контроллера (`api/`, `main.py`) + тесты API и интеграционная проверка
6. Frontend (отдельный этап)
