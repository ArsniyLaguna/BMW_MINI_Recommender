# A00 · Архитектура BMW/MINI Recommender

Проектируем один сайт на Django с PostgreSQL, Django Templates и Bootstrap. ML вызывается как Python-модуль в том же процессе. A01 проверяет совместимость Python 3.12, Django 5.2 LTS, PostgreSQL 16 и библиотек ML, фиксирует версии и настраивает Docker Compose.

[Контракты](contracts.md) задают маршруты, формы, контекст страниц, VIN и интерфейсы ML. [Схема данных](data_schema.md) задаёт CSV, ключи и соответствия ORM. До миграций D3 рассматривает добавление полей `CompatibilityRule.key`, `Feature.source_url` и `CompatibilityRule.retrofit_note`. Последнее поле хранит необязательное описание будущих работ по дооснащению для конкретного `rule_key`. Оно не входит в исходные требования к оборудованию автомобиля. D2 проверяет A00, D3 также подтверждает маршруты и ORM. Изменения интерфейсов согласуем с владельцами затронутых задач на примерах до и после.

## Как строится выдача

1. **Каталог.** D1 сверяет открытые источники BMW и MINI, сохраняет ссылки и уровень проверки, объединяет одинаковые функции под одним `feature_key`. A06 импортирует снимок каталога в PostgreSQL по стабильным ключам. В той же транзакции удаляет правила, чьи `rule_key` исчезли из снимка, и отключает отсутствующие функции (`active=false`). Повторный импорт того же снимка сохраняет PK и число записей.
2. **Гараж.** Пользователь вводит автомобиль вручную или после уведомления отправляет VIN через Django в NHTSA vPIC. Ответ заполняет форму. Пользователь подтверждает кузов и оборудование отдельным POST. При сбое доступен ручной ввод. Полный VIN в логи не попадает.
3. **Отбор.** При пересчёте Django проверяет авторизацию, CSRF и владельца машины. A07 применяет технические правила. A19 исключает неактивные, установленные и несовместимые функции, допускает дооснащение только с согласия владельца. Для `unknown` есть отдельный блок «Требуется уточнение».
4. **Ранжирование.** A19 вызывает `get_recommendations(user_id, car_id, candidate_ids, limit=10)`. Адаптер переводит PK в ключи, передаёт профиль, историю и кандидатов в A16 и возвращает ID из исходного списка. ML оценивает интерес только среди допущенных функций. Артефакты загружаются лениво один раз на процесс. Резервный режим явно отмечается.
5. **Обратная связь.** Django сохраняет баллы, версию модели, причину и статус из A07. GET показывает результат. Действия через POST меняют историю и избранное. Следующий пересчёт учитывает их без обучения в HTTP-запросе.

## Данные и интеграция

A01 задаёт `ML_MODEL_VERSION=v1` в `.env.example`. Команды D2 `train_models` и `evaluate_models` и сайт используют одну переменную `ML_MODEL_VERSION`. Для нового обучения выбирают новую версию, например `v2`, без перезаписи прежних артефактов. Подробности — в [контрактах](contracts.md).

Рабочее решение по [ТЗ, §§ 8 и 18](../BMW_MINI_PROJECT_SPEC.md) — использовать `synthetic`, начать без ожидания ответа преподавателя. Допустимость для защиты остаётся открытым вопросом. Генератор использует каталог и ту же чистую функцию A07 без Django, VIN и запросов к провайдеру. Виртуальные профили хранятся в файлах отдельно от аккаунтов сайта.

1. После слияния A00 в `develop` параллельно начать A03/A04, A13 и A01. Для разработки на согласованных примерах отделять фикстуры от реальных данных. Полные зависимости указаны в [реестре](TASKS.md).
2. A05 передаёт малый каталог A06 и A11. A11 генерирует 300 профилей с `seed=42`. A12 разделяет данные по пользователям для cold start и по времени для warm start. A16 обучает и сохраняет комплект моделей. D2 передаёт D1 версию, схему входа и команду обучения, D3 передаёт маршруты, формы и контекст.
3. Проверить A19 вместе с A20/A21 на обученной модели. Для двух владельцев одинакового автомобиля с разными интересами сравнить порядок выдачи. После отметки «Установлено» проверить исключение функции при пересчёте.
4. Расширить проверенный каталог и повторить генерацию, обучение и оценку с `seed=42` на **50 000 профилей и около 1 млн событий**. При нехватке кандидатов записать фактический объём без искусственных дублей. A17 сравнивает пять методов на одинаковых кандидатах отдельно для cold и warm. Метрики характеризуют симуляцию. D1 и D3 проверяют сайт с той же версией данных и моделей.
5. После A22–A25 в A26 воспроизвести запуск на чистой копии, сверить версии полных артефактов и результаты. Большие файлы остаются вне Git. Условия выпуска определяет [регламент](../AGENTS.md).

## Кто меняет файлы

Пути от корня проекта. Фигурные скобки перечисляют варианты. Каждой задаче принадлежат её тесты и примеры в `tests/Axx/`, где Axx — ID задачи. Сквозные тесты A23 идут в `tests/integration/`. A01 подключает в корневом URLconf пустые `apps/*/urls.py` с `app_name` и `urlpatterns = []`. После слияния A01 каждый такой файл переходит к владельцу приложения из таблицы. Для главной до A20 проверять разрешение маршрута, после A20 — рендеринг страницы. A01 даёт в `README.md` ссылку на начальную инструкцию запуска. После слияния A01 файл `README.md` переходит к A25. Для A11, A16 и A17 префикс `commands/` означает `apps/recommendations/management/commands/`.

| ID | Автор | Файлы и результаты |
|---|---|---|
| A00 | D1 | `docs/{architecture,contracts,data_schema,TASKS}.md` |
| A01 | D3 | `config/` (включая `GET /` через `TemplateView` в `config/urls.py`), `manage.py`, `apps/*/apps.py`, `apps/__init__.py`, `apps/*/__init__.py`, `ml/__init__.py`, `requirements.txt`, `Dockerfile`, `docker-compose.yml`, `.env.example`, `.gitignore`, `pytest.ini`, `.github/workflows/`, `docs/setup.md` |
| A02 | D3 | `apps/*/{models,admin}.py`, `apps/*/migrations/`, `apps/*/fixtures/` |
| A03 | D1 | `ml/data/staging/bmw/` |
| A04 | D1 | `ml/data/staging/mini/` |
| A05 | D1 | `ml/normalize_catalog.py`, `ml/data/raw/`, `ml/data/fixtures/catalog/`, `docs/catalog.md` |
| A06 | D3 | `apps/catalog/management/commands/import_catalog.py`, `apps/catalog/services/import_catalog.py`, `docs/import_report.md` |
| A07 | D1 | `apps/catalog/compatibility.py` (чистые правила), `apps/catalog/services/compatibility.py` (ORM) |
| A08 | D3 | `apps/accounts/{views,forms,urls}.py`, `apps/accounts/services/profile.py` |
| A09 | D1 | `apps/vehicles/services/vin.py`, `docs/vin.md` |
| A10 | D3 | `apps/vehicles/{views,forms,urls}.py` |
| A11 | D2 | `ml/generate_dataset.py`, `commands/generate_dataset.py`, синтетические CSV и `data_manifest.json` в `ml/data/processed/` |
| A12 | D2 | `ml/{preprocessing,split}.py`, `ml/data/processed/{schema,split_manifest}.json` |
| A13 | D2 | `ml/{baseline,content_based}.py` |
| A14 | D2 | `ml/collaborative.py` (включая сохранение матрицы, маски и ключей KNN) |
| A15 | D2 | `ml/catboost_model.py` (включая сохранение и загрузку `.cbm`) |
| A16 | D2 | `ml/{hybrid,train,inference}.py`, `commands/train_models.py`, сборка комплектов `ml/artifacts/v1/`, `ml/artifacts/v2/` и далее средствами A12–A15 |
| A17 | D2 | `ml/evaluate.py`, `commands/evaluate_models.py`, `ml/reports/` с `metrics.csv` и графиками |
| A18 | D3 | `apps/interactions/{views,forms,urls}.py`, `apps/interactions/services/` |
| A19 | D1 | `apps/{catalog,recommendations}/{views,forms,urls}.py`, `apps/recommendations/services/candidates.py`, `apps/recommendations/services/ranking.py`, `ml/predictor.py` |
| A20 | D3 | `templates/base.html`, `templates/home.html`, `templates/{accounts,vehicles}/`, `static/css/base.css`, `static/js/vin.js` |
| A21 | D3 | `templates/{catalog,recommendations,interactions}/`, `static/css/recommendations.css`, `static/js/recommendations.js` |
| A22 | D2 | `docs/ui_review.md`, `docs/ui_screenshots/` |
| A23 | D3 | `tests/integration/`, `docs/qa_report.md` |
| A24 | D1 | `docs/ml_audit.md` |
| A25 | D2 | `README.md`, `docs/{demo,results}.md` с проверенными командами из A01 и результатами A17 |
| A26 | D1 | `docs/release_checklist.md` |
