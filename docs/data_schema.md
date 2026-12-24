# A00 · Схема данных v1

Основа — [ТЗ, разделы 6–10](../BMW_MINI_PROJECT_SPEC.md). Заголовки ниже дословно сохраняют порядок столбцов. Адаптеры, решение о совместимости и формат выдачи описаны в [контрактах](contracts.md). Это проект для ревью D2 и D3. Примеры не подтверждают технические факты.

## Восемь CSV

UTF-8, первая строка — заголовок, разделитель — запятая. Внутренние двойные кавычки в поле в кавычках удваиваются. Пропуск — пустое поле только для типов с `?`. По умолчанию поле — непустая строка. Ключи чувствительны к регистру, без пробелов по краям, остаются неизменными при переименовании. Не применять автоматическое распознавание пропусков к строковым кодам. Числа конечные, десятичный разделитель — точка. В CSV bool записывается как 0/1, в JSON — true/false. Время — ISO 8601 UTC с суффиксом Z.

| Каталог D1, ml/data/raw/ | Заголовок |
|---|---|
| car_models.csv | `car_key,brand,chassis,name,year_from,year_to` |
| categories.csv | `category_key,name` |
| features.csv | `feature_key,category_key,name,description,implementation_type,price_min,price_max,complexity,source_url` |
| compatibility.csv | `rule_key,car_key,feature_key,year_from,year_to,requirements_json,outcome,source_url,verification_status` |

| Синтетика D2, ml/data/processed/ | Заголовок |
|---|---|
| users.csv | `user_key,budget_rub,retrofit_allowed,source` |
| user_cars.csv | `user_car_key,user_key,car_key,year,region,head_unit,equipment_json,sa_codes_json,source` |
| preferences.csv | `user_key,category_key,interest_level,source` |
| interactions.csv | `event_key,user_key,user_car_key,feature_key,event_type,timestamp,source` |

Первый столбец уникален в каждом файле, кроме preferences.csv, где уникальна пара `(user_key,category_key)`. Остальные поля с суффиксом `_key` ссылаются на одноимённый ключ соответствующего файла. Пользователь события обязан совпадать с владельцем машины.

### Типы и справочники

- `car_key` равен `brand:chassis`, например `BMW:G20`, `MINI:F56`. Марка BMW или MINI, код кузова прописными латинскими буквами и цифрами. Годы — четырёхзначные int, границы включительны и упорядочены. У кузова обе обязательны и задают подтверждённый охват каталога. Для выпускаемой модели `year_to` — последний подтверждённый модельный год. Без подтверждённых границ оставить запись в staging. Год машины должен попадать в охват. У правила каждая граница int?, пропуск сохраняет соответствующую границу кузова. Итоговый интервал должен пересекать охват.
- Фиксированный порядок категорий для анкеты и векторов — `comfort` (Комфорт), `multimedia` (Мультимедиа), `lighting` (Освещение), `instruments` (Приборы), `driver_assistance` (Помощь водителю), `climate` (Климат), `exterior` (Экстерьер).
- `feature_key` — snake_case по выражению `^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$`. Одна логическая функция, например `wireless_carplay`, имеет один ключ на все кузова. `rule_key` — отдельный постоянный код условия, например `bmw_g20_wireless_carplay_01`. На одну пару кузов–функция допустимы разные правила.
- `implementation_type` — coding, activation или retrofit. `complexity` — low, medium или high. `price_min`, `price_max`, `budget_rub` — int? ≥ 0 в рублях. При обеих границах минимум ≤ максимума. Цены ориентировочные. Нулевой бюджет известен. Жёсткий фильтр бюджета включается только по запросу.
- `outcome` — compatible, retrofit_required или incompatible. `unknown` вычисляет A07. `verification_status` — verified, unverified или conflict. Только verified может подтвердить разрешение или запрет. Конфликты передавать A07. Оба `source_url` — абсолютные HTTP(S) URL источников.
- `requirements_json` — объект ровно с четырьмя массивами непустых строк, как в примере ниже. Пустой массив снимает ограничение. Группы соединяются по AND, внутри `*_any` достаточно одного значения, внутри `*_all` нужны все. Коды должны точно совпадать с нормализованными значениями автомобиля.
- `region`, `head_unit` — str?. `equipment_json` — объект код → true, false или null. Отсутствие кода и null означают неизвестность. VIN с equipment=null даёт при сохранении `{}`. `sa_codes_json` — массив строк либо пропуск всего поля. `[]` означает известный пустой список. Внутри массивов пропуски недопустимы.
- Синтетические `user_key`, `user_car_key`, `event_key` начинаются с `syn_`, все четыре `source` равны `synthetic`. На профиль одна машина и семь разных категорий. `interest_level` — float от 0 до 1, `retrofit_allowed` — bool. Django делит оценку формы 0–5 на 5 один раз до сохранения. Синтетика уже нормализована.

## Каталог → PostgreSQL

A03/A04 сохраняют материалы в `ml/data/staging/bmw/` и `ml/data/staging/mini/`. По ключу кузова, функции и правила записывают URL, дату, уровень проверки и ограничения источника. Подходят [BimmerCode](https://bimmercode.app/cars/), доступная документация и подтверждённые случаи с разрешённым использованием. A05 объединяет сведения в raw, сохраняет пробелы в охвате и готовит малый набор в `ml/data/fixtures/catalog/`.

**ADR для D3, требуется подтверждение до A02.** В §6 ТЗ у CompatibilityRule отсутствует ключ из CSV, а у Feature нет поля для URL. Предлагаем добавить в ORM `CompatibilityRule.key` (уникальная строка из rule_key) и `Feature.source_url` (из features.csv). Для описания будущих работ предлагаем `CompatibilityRule.retrofit_note` (str?). Восемь CSV и структура `requirements_json` сохраняются.

**Заметки к снимку.** Для первичной загрузки в пустую БД достаточно четырёх CSV без заметок и манифеста. В необязательном `source_notes.json` рядом с каталогом на верхнем уровне находятся `catalog_version` (строка) и разделы `cars`, `features`, `rules`. В каждом разделе ключ записи указывает на объект с полями `source_url`, `verified_at` (UTC или null), `verification_status`, `note` (строка). Для `retrofit_required` поле `rules[rule_key].retrofit_note` — необязательная непустая строка с подтверждёнными будущими работами. В `requirements_json` входят только исходные условия.

- A05 при изменении правила выпускает новую версию каталога и перепроверяет заметку перед переносом. A06 сверяет `catalog_version` заметок с манифестом и ищет правило по `rule_key` с совпадающими `source_url` и `verification_status`. Без манифеста или при расхождении привязка не подтверждена.
- Перед сравнением снимка с БД A06 заново определяет `verified_at` и `retrofit_note` из привязанной заметки. При отсутствии привязки оба поля равны null. Отсутствующая дата остаётся null даже при известном времени импорта. Если описание удалено или исход правила уже не `retrofit_required`, записать `retrofit_note=null` поверх прежнего значения. Общее поле `note` не подставлять.
- A07 получает в разобранном правиле `retrofit_note` (при пропуске null). Это поле не влияет на совместимость. Для согласованных работ `compatibility_details` возвращает описание в `conditions`, A19 передаёт его в карточку, A21 показывает. При нехватке или расхождении сведений о работах выводить «Состав дооснащения нужно уточнить».

### Импорт A06 · `import_catalog --path ml/data/raw`

**ADR для D3, требуется согласование до A06.** Каталог — полный снимок A05. Для изменения непустого рабочего каталога принимать только выпуск из `ml/data/raw/` с его проверенным `data_manifest.json`. Частичные поставки, staging и замену рабочего каталога мини-набором отклонять до записи. Фикстуры и повторный импорт примера ниже проверять только в отдельной тестовой БД.

1. Проверить четыре файла, заголовки, типы, диапазоны, перечисления, уникальность, все FK внутри снимка и структуру JSON. Если манифест приложен, сверить версию схемы, количество строк и SHA-256 каждого CSV. Проверить заметки, если приложены. При ошибке сообщить файл, строку, поле и причину.
2. В одной транзакции до записи сравнить ключи и нормализованные значения снимка с БД с учётом правил обновления ниже. Если нет вставок, изменений, удалений или отключений, завершить успешно без записи. Так можно повторить первичную загрузку тех же четырёх CSV без манифеста. Если непустой рабочий каталог изменится, а манифеста нет, отклонить импорт. Для разрешённой загрузки выполнить upsert по стабильным ключам в порядке CarModel, Category, Feature, CompatibilityRule. Заменить ссылки на локальные FK, `requirements_json` разобрать в `requirements`. Новый Feature активен. У существующего сохранить `active`, даже при возвращении ключа после перерыва. Ранее отключённую функцию может включить администратор после проверки. Так импорт не отменит ручную блокировку.
3. В той же транзакции удалить только CompatibilityRule с отсутствующими в снимке `rule_key`. На эти строки нет входящих FK. Для отсутствующих в снимке Feature установить `active=false`. Сохранить справочники и все пользовательские записи. Без применимых правил A07 возвращает `unknown`, A19 исключает функцию из основного рейтинга.
4. При ошибке откатить все изменения. Вывести количества созданных, изменённых и неизменённых строк, отдельно число удалённых правил и отключённых функций. Повтор того же снимка сохраняет PK и количества, повторных удалений и отключений нет.

**Проверка смены снимка.** В мини-каталоге ниже `demo_01` подтверждает `demo_light` для BMW:G20 2021. Во втором тестовом снимке убрать только строку `demo_01` и обновить манифест, если он приложен. После импорта `demo_light` остаётся активной с прежним PK, но её статус меняется с `compatible` на `unknown`. Повторить импорт второго снимка и убедиться, что осталось одно правило `demo_02`. При ошибке проверки второго снимка вместо этого должен целиком сохраниться первый.

### Модели A02

Локальные PK — целые числа. Для связей с пользователем использовать `settings.AUTH_USER_MODEL` (штатный User). Типы одноимённых полей сохраняются. Все `created_at` — время UTC.

| Модель | Поля и связи помимо PK |
|---|---|
| CarModel | key ← car_key (unique), brand, chassis, name, year_from, year_to |
| Category | key ← category_key (unique), name |
| Feature | key ← feature_key (unique), category FK, name, description, implementation_type, price_min?, price_max?, complexity, active bool, source_url по ADR |
| CompatibilityRule | key по ADR, feature и car_model FK, year_from?, year_to?, requirements JSON, outcome, source_url, verified_at?, verification_status, retrofit_note str? по ADR |
| UserCar | user и car_model FK, vin str?, year, region?, engine str?, head_unit?, equipment JSON, sa_codes JSON?, vin_provider str?, created_at |
| UserPreference | user и category FK (пара unique), interest_level |
| UserProfile | user OneToOne, budget_rub?, retrofit_allowed |
| Interaction | user_car и feature FK, event_type, source (real для сайта, synthetic для фикстур), created_at соответствует timestamp |
| Favorite | user_car и feature FK (пара unique), created_at |
| Recommendation | user_car и feature FK, score float, content_score/knn_score/catboost_score каждый float?, model_version, reason, compatibility_status, created_at |

Предлагаем D3 защитить FK на справочники от удаления при наличии ссылок, личные данные удалять каскадно с владельцем или машиной. Реальный владелец может иметь несколько машин. История и избранное относятся к выбранной машине. Все баллы в [0,1], отсутствующий компонент — null. В сохранённой выдаче compatibility_status берётся у A07 после фильтра A19. Синтетику держать вне рабочих аккаунтов и истории сайта. VIN, персональные данные и ответы провайдера в ML не попадают.

## Мини-каталог для проверки чтения

Только фикстура. Домены .invalid условны. Проверка — 1 кузов, 7 категорий, 2 функции, 2 правила. Для BMW:G20 2021 с неизвестным оборудованием ожидаются compatible у demo_light и unknown у demo_audio. При `{"amp":true}` обе функции проходят фильтр при прочих равных.

**car_models.csv**

```csv
car_key,brand,chassis,name,year_from,year_to
BMW:G20,BMW,G20,Тест,2021,2021
```

**categories.csv**

```csv
category_key,name
comfort,Комфорт
multimedia,Мультимедиа
lighting,Освещение
instruments,Приборы
driver_assistance,Помощь водителю
climate,Климат
exterior,Экстерьер
```

**features.csv**

```csv
feature_key,category_key,name,description,implementation_type,price_min,price_max,complexity,source_url
demo_light,lighting,Свет,Тест A,coding,1000,3000,low,https://example.invalid/light
demo_audio,multimedia,Аудио,Тест B,activation,,,medium,https://example.invalid/audio
```

**compatibility.csv**

```csv
rule_key,car_key,feature_key,year_from,year_to,requirements_json,outcome,source_url,verification_status
demo_01,BMW:G20,demo_light,,,"{""head_units_any"":[],""equipment_all"":[],""sa_codes_all"":[],""regions_any"":[]}",compatible,https://example.invalid/01,verified
demo_02,BMW:G20,demo_audio,,,"{""head_units_any"":[],""equipment_all"":[""amp""],""sa_codes_all"":[],""regions_any"":[]}",compatible,https://example.invalid/02,verified
```

## События и история

A11 вызывает тот же фильтр A07, что и Django. В ML передают только активных кандидатов после отбора по [контракту](contracts.md). Для статуса retrofit_required или типа retrofit обязательно согласие на дооснащение. Из остальных статусов допустим только compatible. Известную установку исключают до ранжирования по любому прошлому событию installed или подтверждённому `equipment["installed:<feature_key>"] = true`. Префикс `installed:` зарезервирован для функций. Простые коды вроде `amp` описывают оборудование.

| event_type | Оценка KNN | Маска | target CatBoost |
|---|---:|---:|---:|
| Нет события | — | 0 | — |
| view | 1 | 1 | — |
| dislike | 0 | 1 | 0 |
| like | 3 | 1 | 1 |
| favorite | 4 | 1 | 1 |
| installed | 5 | 1 | 1 |

До момента расчёта для пары (user_car_key, feature_key) берём последнюю явную реакцию, при её отсутствии — просмотр. Порядок по timestamp, при равенстве по event_key лексикографически, на сайте по created_at и PK. Повторный клик не суммируется. В словаре истории отсутствующие ключи пропускаются, явный 0 сохраняется. Например, dislike → view оставляет оценку 0 при маске 1. Для KNN две CSR-матрицы одной формы (user_key × feature_key) с общим порядком ключей, числовая и булева. Учитывать оценки только по маске и исключать самого пользователя из соседей.

## Версии и разбиение

- A05 пишет `ml/data/raw/data_manifest.json`. Обязательны `schema_version` (строка "1" для всех файлов), `catalog_version` (строка версии каталога), `files` (имя CSV → объект с `rows` int без заголовка и `sha256` строкой из 64 строчных hex-цифр по байтам файла), `gaps` (массив строк с пробелами охвата).
- A11 в `ml/data/processed/data_manifest.json` сохраняет эти сведения, расширяет files до восьми CSV и добавляет `dataset_version` (строка версии выборки), `seed` (int, по умолчанию 42), `stats` (объект). В stats нужны количества явных меток по классам, доли событий по типам, распределения машин по кузовам и событий по категориям, доля наблюдаемых пар среди допустимых на старте. При смене данных менять соответствующую версию.
- Малый прогон — 300 профилей. Цель полного — 50 000 профилей, столько же машин, 350 000 предпочтений и около 1 млн событий. При нехватке допустимых функций брать доступные без искусственных дублей и фиксировать фактический объём. Это оценка на синтетической выборке.
- A12 сохраняет в processed `schema.json` и `split_manifest.json`. A16 копирует оба файла и data_manifest.json в одну папку версии модели, например `ml/artifacts/v1/`, затем `ml/artifacts/v2/`. Версии схемы, каталога, выборки и модели независимы.

**ADR для D2, требуется ревью.** Предлагаем один обучающий набор для cold и warm, чтобы сравнивать одни и те же модели. В split_manifest.json записать schema_version, dataset_version, seed, объект `cold` со списками user_key для train, validation, test (перемешивание с seed, 80/10/10 без пересечений) и объект `warm` с двумя общими UTC-границами `validation_from < test_from`. Зафиксировать границы до оценки. Окно включает свою левую границу и исключает правую.

1. Обучение и доступная история — только train-пользователи строго до validation_from. В окнах warm validation и warm test оцениваем только тех же пользователей с известной историей. Не добавляем оценочные события в матрицу, популярность или признаки.
2. Для cold берём пользователей validation в окне validation и пользователей test в окне test, каждый раз без истории. KNN недоступен. Остальные события этих пользователей исключаем из эксперимента. Параметры выбираем только на validation.
3. Сначала разбиваем, затем сворачиваем события внутри окна. Для оценки исключаем уже известные установки и пары с явной реакцией в предыдущих окнах данного сценария. Для всех методов сохраняем общий пул технически допустимых пар с явными отложенными ответами, для ранжирования берём пользователей хотя бы с одним положительным ответом. Отдельно указать фактические размеры групп, пропуски оценок и длину выдачи min(K, размер пула).

## Признаки CatBoost для обучения и прогноза

Одна функция A12 строит строку на кандидата по состоянию до реакции. В schema.json записать schema_version, `category_order` (список семи ключей выше), `features` (упорядоченный массив объектов с name, dtype и nullable). Типы str — категориальные, int и float — числовые. Знак ? в таблице означает nullable=true. Числовой null передаётся CatBoost как NaN. Пропущенный категориальный признак заменяется строкой UNKNOWN. Обязательные ключи проверяются до построения признаков.

| Порядок | Поля | Тип | Значение |
|---|---|---|---|
| 1–2 | brand, chassis | str | Из проверенного car_key |
| 3 | year | int | Год машины |
| 4 | head_unit | str | Код блока либо UNKNOWN |
| 5–8 | category_key, feature_key, implementation_type, complexity | str | Поля функции в указанном порядке |
| 9 | price_mid | float? | (price_min + price_max) / 2 при наличии обеих цен |
| 10 | budget_rub | float? | Бюджет профиля |
| 11 | interest_level | float | Нормализованный интерес к категории функции |
| 12 | retrofit_allowed | int | 0 или 1 |
| 13 | content_score | float? | Косинус с one-hot категории, null при нулевом векторе |
| 14 | price_to_budget | float? | price_mid / budget_rub при известной цене и бюджете > 0, иначе null |

Для demo_light с единственным ненулевым интересом lighting=1 и бюджетом 10 000 получаем price_mid=2000, content_score=1, price_to_budget=0.2. При бюджете 0 сохраняем budget_rub=0 и получаем price_to_budget=null.

Только в обучающей и оценочной таблицах рядом хранится `target` (int 0/1 по явной реакции). Его отделяют от входа модели. Не включать в признаки ID владельца, время события, event_type, скрытые параметры генератора, KNN, итоговый балл и данные после реакции.
