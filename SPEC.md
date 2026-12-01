Локальный сайт для интервального повторения.

#### Технологии
##### Backend:
- Python (3.14+)
- FastAPI
- PostgreSQL
- msgspec
###### Вспомогательное
- ruff
- mypy
- wemake-python-styleguide
##### Frontend
- TODO

Карточки хранятся в md формате.

Примерная архитектура:
src/
- spaced-repititions/
- - repository/
- - domain/
- - router.py
- - main.py
tests/

Соблюдай слоистую архитектуру. Обязательно напиши юнит-тесты для проверки логики.

#### Доменные модели
##### Карточка
- id
- name
- text
##### Колода
- id
- name
- cards

#### Роуты:
GET /api/card/{id} - карточка с конкретным id
GET /api/cards - все карточки
POST /api/card - добавить карточку
GET /api/deck/{id}/cards - карточки из определённой колоды
GET /api/card - карточка, искомая по опциональным параметрам: name, deck_name, tag
GET /api/deck/{id}/card/next - получение следующей карточки по алгоритму
