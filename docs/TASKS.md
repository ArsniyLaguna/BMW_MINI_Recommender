# Реестр задач

Таблица фиксирует исходные зависимости и назначения из [регламента](../AGENTS.md). Оперативные статусы, ветки, SHA и ссылки на PR ведём в [GitHub Issues](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues). Перед началом задачи проверяем слияние её зависимостей в `develop`.

[D1 — Арсений](team/D1_ARSENIY.md) ([ArsniyLaguna](https://github.com/ArsniyLaguna)), [D2 — Александр](team/D2_ML.md) ([Aleksandr12234](https://github.com/Aleksandr12234)), [D3 — Вадим](team/D3_DJANGO.md) ([Vadim1044](https://github.com/Vadim1044)). [Границы файлов и этапы интеграции](architecture.md).

| ID | Задача | Автор | Внешнее ревью | Модель / усилие | Зависимости | Issue |
|---|---|---|---|---|---|---|
| A00 | Архитектор | D1 | D2 | gpt-6.3-astra / medium | — | [#1](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/1) |
| A01 | Инфраструктура | D3 | D1 | gpt-6.1-sol / medium | A00 | [#2](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/2) |
| A02 | Схема БД | D3 | D1 | gpt-6.2-sol / medium | A01 | [#3](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/3) |
| A03 | Технические данные BMW | D1 | D3 | gpt-6.2-sol / medium | A00 | [#4](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/4) |
| A04 | Технические данные MINI | D1 | D3 | gpt-6.2-sol / medium | A00 | [#5](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/5) |
| A05 | Нормализация каталога | D1 | D2 | gpt-6.2-sol / low | A03, A04 | [#6](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/6) |
| A06 | Импорт каталога | D3 | D2 | gpt-6.1-sol / medium | A02, A00 | [#7](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/7) |
| A07 | Совместимость | D1 | D2 | gpt-6.2-sol / medium | A02, A00 | [#8](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/8) |
| A08 | Аккаунты и предпочтения | D3 | D2 | gpt-6.1-sol / medium | A02 | [#9](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/9) |
| A09 | VIN API | D1 | D3 | gpt-6.2-sol / medium | A01, A00 | [#10](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/10) |
| A10 | Гараж | D3 | D1 | gpt-6.2-sol / medium | A02, A09 | [#11](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/11) |
| A11 | Синтетический генератор | D2 | D1 | gpt-6.2-sol / medium | A05, A07 | [#12](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/12) |
| A12 | Подготовка данных и split | D2 | D1 | gpt-6.2-sol / medium | A11 | [#13](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/13) |
| A13 | Baseline и Content-Based | D2 | D3 | gpt-6.2-sol / low | A00 | [#14](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/14) |
| A14 | Collaborative KNN | D2 | D3 | gpt-6.2-sol / medium | A12 | [#15](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/15) |
| A15 | CatBoost | D2 | D1 | gpt-6.2-sol / medium | A12 | [#16](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/16) |
| A16 | Гибрид и общий ML runner | D2 | D1 | gpt-6.2-sol / medium | A13, A14, A15 | [#17](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/17) |
| A17 | Эксперименты и метрики | D2 | D3 | gpt-6.2-sol / medium | A16, A12 | [#18](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/18) |
| A18 | Обратная связь | D3 | D1 | gpt-6.1-sol / medium | A02 | [#19](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/19) |
| A19 | Интеграция Backend + ML | D1 | D2 | gpt-6.2-sol / medium | A06, A07, A08, A10, A16, A18 | [#20](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/20) |
| A20 | Frontend: базовые страницы | D3 | D2 | gpt-6.1-sol / medium | A00, A01 | [#21](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/21) |
| A21 | Frontend: каталог и рекомендации | D3 | D2 | gpt-6.2-sol / low | A00, A20 | [#22](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/22) |
| A22 | Визуальная проверка UI | D2 | D3 | gpt-6.1-terra / medium | A19, A20, A21 | [#23](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/23) |
| A23 | Независимый инженер QA | D3 | D1 | gpt-6.2-sol / medium | A19, A20, A21 | [#24](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/24) |
| A24 | Независимый аудит ML/контрактов | D1 | D3 | gpt-6.3-astra / medium | A17, A19 | [#25](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/25) |
| A25 | Документация и защита | D2 | D3 | gpt-6-luna / medium | A17, A19 | [#26](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/26) |
| A26 | Release / итоговый запуск | D1 | D2 | gpt-6.2-sol / medium | A22, A23, A24, A25 | [#27](https://github.com/ArsniyLaguna/BMW_MINI_Recommender/issues/27) |

## Очередь D1

1. A00 передать D2 на внешнее ревью и D3 на подтверждение ORM и маршрутов.
2. После A00 вести A03 и A04 параллельно. По их итогам собрать малый каталог A05. После A01 взять A09 для гаража, после A02 отдать приоритет A07 для генератора. A05 и A07 вместе открывают A11.
3. После слияния всех зависимостей A19 связать Django с ML и проверить выдачу вместе с A20/A21. После A17 и A19 провести A24 отдельной сессией. Стык A19 дополнительно проверяет D3. После A22–A25 провести A26 с внешним ревью D2.

**Внешние ревью, которые проводит D1.** Сначала A01 и A02. Далее по мере поступления PR от D3 — A10 и A18, от D2 — A11, A12, A15 и A16. После интеграции — A23 от D3. Проверка, которая задерживает коллегу, приоритетнее следующей свободной задачи. Для каждого PR сверить все коммиты и пробное слияние с актуальной `develop` в отдельной копии. Решение привязать к проверенному HEAD SHA.
