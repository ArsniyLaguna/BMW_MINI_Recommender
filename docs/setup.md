# Запуск BMW/MINI Recommender

Нужны Python 3.12 и архив моделей Александра `BMW-MINI-ML-v1.zip`.
Django и ML устанавливаются в одно окружение. SQLite входит в Python.

## Чистый запуск

Из корня проекта на macOS или Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
unzip /путь/к/BMW-MINI-ML-v1.zip 'ml/artifacts/v1/*' -d .
python manage.py migrate
python manage.py import_catalog --path ml/data/raw
python manage.py check
python -m pytest -q
python manage.py runserver
```

В Windows PowerShell используйте `py -3.12 -m venv .venv`,
`.venv\Scripts\Activate.ps1` и `Copy-Item .env.example .env`.
Распакуйте архив в отдельную папку через `Expand-Archive`, затем перенесите
`ml/artifacts/v1` в папку `ml/artifacts` проекта. Исходники ML берутся из Git.
Для общей копии установите своё значение `SECRET_KEY` в `.env`.

Путь к базе задаёт `SQLITE_PATH`, по умолчанию это `db.sqlite3` в корне.
Импорт сверяет манифест и заменяет четыре таблицы каталога в одной транзакции.
Повторный импорт той же версии сохраняет состав каталога.
Ключ `ML_MODEL_VERSION` выбирает каталог артефактов, по умолчанию `v1`.
Подробности воспроизведения комплекта есть в [инструкции ML](../ml/README.md).

## Docker

После подготовки `.env` и распаковки артефактов выполните `docker compose up --build`.
Compose применяет миграции, импортирует каталог и хранит SQLite в томе `sqlite_data`.

## Состояние этой ветки

Инфраструктура, каталог и модели готовы к подключению страницы.
Одностраничный интерфейс реализуется в ветке Александра.
