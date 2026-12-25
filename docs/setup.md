# Запуск проекта BMW/MINI Recommender

## Требования

- Python 3.12
- PostgreSQL 16 (локально или контейнер)
- Docker и Docker Compose (опционально, для запуска через compose)

## 1. Виртуальное окружение и зависимости

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2. Переменные окружения

```bash
cp .env.example .env
```

Заполните `.env`. Обязательные переменные: `SECRET_KEY`, `POSTGRES_DB`,
`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`.
`ML_MODEL_VERSION` задаёт версию комплекта ML-артефактов (по умолчанию `v1`).

## 3. База данных

### Вариант А — через Docker Compose

```bash
docker compose up -d db
```

Compose поднимает PostgreSQL 16 и веб-сервис, применяющий миграции.

### Вариант Б — локальный PostgreSQL

```bash
createdb bmw_mini
psql -c "CREATE USER bmw_mini WITH PASSWORD 'bmw_mini';"
psql -c "ALTER DATABASE bmw_mini OWNER TO bmw_mini;"
```

Если сервер слушает unix-сокет в нестандартном каталоге (например `/tmp`),
укажите `POSTGRES_HOST=/tmp` и пустой `POSTGRES_PASSWORD` в `.env`.

## 4. Миграции и проверка

```bash
python manage.py check
python manage.py migrate
python manage.py runserver
```

Главная страница — http://127.0.0.1:8000/.

## 5. Тесты

```bash
pytest
```

Для тестов используется та же PostgreSQL из `.env`; pytest-django создаёт
отдельную тестовую базу.

## 6. Запуск через Docker Compose целиком

```bash
cp .env.example .env
docker compose up --build
```

Веб-сервис доступен на http://127.0.0.1:8000/, миграции применяются при старте.

## Примечания

- Каталог `.venv/` и файл `.env` в репозиторий не попадают.
- CI (`.github/workflows/ci.yml`) поднимает PostgreSQL как service-контейнер и
  выполняет `manage.py check` и `pytest` на Python 3.12.
