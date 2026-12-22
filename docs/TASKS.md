# Реестр задач

Начальное состояние — ни одна задача разработки не выполнена. A00 доступна к запуску, остальные задачи ожидают выполнения зависимостей. После публикации репозитория заведите GitHub Issues согласно AGENTS.md.

D1 — Арсений, D2 — Александр, D3 — Вадим.

| ID | Задача | Автор | Внешнее ревью | Модель / усилие | Зависимости | Статус |
|---|---|---|---|---|---|---|
| A00 | Архитектор | D1 | D2 | gpt-6.3-astra / medium | — | READY |
| A01 | Инфраструктура | D3 | D1 | gpt-6.1-sol / medium | A00 | TODO |
| A02 | Схема БД | D3 | D1 | gpt-6.2-sol / medium | A01 | TODO |
| A03 | Технические данные BMW | D1 | D3 | gpt-6.2-sol / medium | A00 | TODO |
| A04 | Технические данные MINI | D1 | D3 | gpt-6.2-sol / medium | A00 | TODO |
| A05 | Нормализация каталога | D1 | D2 | gpt-6.2-sol / low | A03, A04 | TODO |
| A06 | Импорт каталога | D3 | D2 | gpt-6.1-sol / medium | A02, A00 | TODO |
| A07 | Совместимость | D1 | D2 | gpt-6.2-sol / medium | A02, A00 | TODO |
| A08 | Аккаунты и предпочтения | D3 | D2 | gpt-6.1-sol / medium | A02 | TODO |
| A09 | VIN API | D1 | D3 | gpt-6.2-sol / medium | A01, A00 | TODO |
| A10 | Гараж | D3 | D1 | gpt-6.2-sol / medium | A02, A09 | TODO |
| A11 | Синтетический генератор | D2 | D1 | gpt-6.2-sol / medium | A05, A07 | TODO |
| A12 | Подготовка данных и split | D2 | D1 | gpt-6.2-sol / medium | A11 | TODO |
| A13 | Baseline и Content-Based | D2 | D3 | gpt-6.2-sol / low | A00 | TODO |
| A14 | Collaborative KNN | D2 | D3 | gpt-6.2-sol / medium | A12 | TODO |
| A15 | CatBoost | D2 | D1 | gpt-6.2-sol / medium | A12 | TODO |
| A16 | Гибрид и общий ML runner | D2 | D1 | gpt-6.2-sol / medium | A13, A14, A15 | TODO |
| A17 | Эксперименты и метрики | D2 | D3 | gpt-6.2-sol / medium | A16, A12 | TODO |
| A18 | Обратная связь | D3 | D1 | gpt-6.1-sol / medium | A02 | TODO |
| A19 | Интеграция Backend + ML | D1 | D2 | gpt-6.2-sol / medium | A06, A07, A08, A10, A16, A18 | TODO |
| A20 | Frontend: базовые страницы | D3 | D2 | gpt-6.1-sol / medium | A00, A01 | TODO |
| A21 | Frontend: каталог и рекомендации | D3 | D2 | gpt-6.2-sol / low | A00, A20 | TODO |
| A22 | Визуальная проверка UI | D2 | D3 | gpt-6.1-terra / medium | A19, A20, A21 | TODO |
| A23 | Независимый инженер QA | D3 | D1 | gpt-6.2-sol / medium | A19, A20, A21 | TODO |
| A24 | Независимый аудит ML/контрактов | D1 | D3 | gpt-6.3-astra / medium | A17, A19 | TODO |
| A25 | Документация и защита | D2 | D3 | gpt-6-luna / medium | A17, A19 | TODO |
| A26 | Release / итоговый запуск | D1 | D2 | gpt-6.2-sol / medium | A22, A23, A24, A25 | TODO |
