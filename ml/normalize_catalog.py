"""Build the A05 catalogue from local A03/A04 staging and a reviewed allowlist."""

import csv
import hashlib
import io
import json
import re
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit


COLUMNS = {
    "car_models": "car_key,brand,chassis,name,year_from,year_to".split(","),
    "categories": "category_key,name".split(","),
    "features": (
        "feature_key,category_key,name,description,implementation_type,"
        "price_min,price_max,complexity,source_url"
    ).split(","),
    "compatibility": (
        "rule_key,car_key,feature_key,year_from,year_to,requirements_json,"
        "outcome,source_url,verification_status"
    ).split(","),
}
CATEGORIES = {
    "comfort": "Комфорт",
    "multimedia": "Мультимедиа",
    "lighting": "Освещение",
    "instruments": "Приборы",
    "driver_assistance": "Помощь водителю",
    "climate": "Климат",
    "exterior": "Экстерьер",
}
NOTE_TABLES = {"cars": "car_models", "features": "features", "rules": "compatibility"}
NOTE_FIELDS = {"source_url", "verified_at", "verification_status", "note"}
REQUIREMENTS = ("head_units_any", "equipment_all", "sa_codes_all", "regions_any")
STATUSES = ("verified", "unverified", "conflict")
FEATURE_KEY = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
SMOKE_CARS = ("BMW:G20", "MINI:F56")
SMOKE_PREFERRED = (
    "digital_speed", "idrive_ringtone", "bluetooth_audio_streaming",
    "welcome_lights_darkness_only", "trip_computer_blank_item", "climate_ac_memory",
)
SHARED_TEXT = {
    "tire_pressure_temperature_display": (
        "Давление и температура шин",
        "Добавляет температуру шин к штатным показаниям давления при наличии данных датчиков.",
    ),
    "startup_screen_idrive": (
        "Начальный экран iDrive",
        "Позволяет выбрать оформление экрана запуска мультимедиа.",
    ),
    "climate_auto_recirculation": (
        "Автоматическая рециркуляция воздуха",
        "Настраивает доступность автоматического управления рециркуляцией воздуха.",
    ),
}


def require(condition, where, reason):
    if not condition:
        raise ValueError(f"{where}: {reason}")


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def check_key(value, where):
    require(nonempty(value) and value == value.strip(), where, "ключ пуст или обрамлён пробелами")


def check_url(value, where):
    parsed = urlsplit(value)
    require(
        parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username
        and not parsed.password and not any(c.isspace() or ord(c) < 32 for c in value),
        where, "ожидается абсолютный HTTP(S) URL источника",
    )
    # Accessing port also validates its syntax and range.
    _ = parsed.port


def json_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "JSON", f"повтор поля {key!r}")
        result[key] = value
    return result


def reject_nul(value, where):
    if isinstance(value, str):
        require("\0" not in value, where, "недопустимый символ NUL")
    elif isinstance(value, dict):
        for key, item in value.items():
            reject_nul(key, where)
            reject_nul(item, where)
    elif isinstance(value, list):
        for item in value:
            reject_nul(item, where)


def read_json(value, where):
    try:
        decoded = json.loads(value, object_pairs_hook=json_object)
        reject_nul(decoded, where)
        return decoded
    except ValueError as exc:
        raise ValueError(f"{where}: {exc}") from exc


def year(value, where):
    require(
        re.fullmatch(r"[0-9]{4}", value) and 1886 <= int(value) <= datetime.now().year + 2,
        where, "ожидается четырёхзначный модельный год",
    )
    return int(value)


def bounds(row, where, model=None):
    years = []
    for field in ("year_from", "year_to"):
        value = row[field]
        years.append(year(value, f"{where} {field}") if value or model is None else int(model[field]))
    start, end = years
    require(start <= end, where, "перевёрнутый диапазон лет")
    if model is not None:
        start = max(start, int(model["year_from"]))
        end = min(end, int(model["year_to"]))
        require(start <= end, where, "диапазон правила вне охвата кузова")
    return start, end


def read_csv(path, table):
    fields = COLUMNS[table]
    optional = {"features": {"price_min", "price_max"}, "compatibility": {"year_from", "year_to"}}
    records = {}
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        require(next(reader, None) == fields, path, "заголовок не соответствует схеме")
        for values in reader:
            where = f"{path}:{reader.line_num}"
            require(len(values) == len(fields), where, "неверное число столбцов")
            reject_nul(values, where)
            row = dict(zip(fields, values))
            for field, value in row.items():
                if field.endswith("_key"):
                    check_key(value, f"{where} {field}")
                elif field not in optional.get(table, ()):
                    require(nonempty(value), where, f"пустое обязательное поле {field}")
            key = values[0]
            require(key not in records, where, f"повтор ключа {key!r}")
            records[key] = row
    return records


def validate_rows(folder, brand, tables):
    cars, categories, features, rules = (tables[name] for name in COLUMNS)
    require(
        {key: row["name"] for key, row in categories.items()} == CATEGORIES,
        folder / "categories.csv", "ожидаются семь категорий из схемы",
    )
    for key, row in cars.items():
        where = f"{folder / 'car_models.csv'} {key}"
        chassis = row["chassis"]
        require(
            row["brand"] == brand and re.fullmatch(r"[A-Z0-9]+", chassis)
            and key == f"{brand}:{chassis}",
            where, "неверный ключ кузова, марка или код",
        )
        bounds(row, where)
    for key, row in features.items():
        where = f"{folder / 'features.csv'} {key}"
        require(FEATURE_KEY.fullmatch(key), where, "feature_key должен быть snake_case")
        require(row["category_key"] in categories, where, "категория отсутствует")
        require(row["implementation_type"] in ("coding", "activation", "retrofit"), where, "неизвестный тип")
        require(row["complexity"] in ("low", "medium", "high"), where, "неизвестная сложность")
        prices = (row["price_min"], row["price_max"])
        require(all(not price or re.fullmatch(r"[0-9]+", price) for price in prices), where, "неверная цена")
        require(not all(prices) or int(prices[0]) <= int(prices[1]), where, "цена min превышает max")
        check_url(row["source_url"], where)
    for key, row in rules.items():
        where = f"{folder / 'compatibility.csv'} {key}"
        require(row["car_key"] in cars, where, "ссылка на отсутствующий кузов")
        require(row["feature_key"] in features, where, "ссылка на отсутствующую функцию")
        bounds(row, where, cars[row["car_key"]])
        require(row["outcome"] in ("compatible", "retrofit_required", "incompatible"), where, "неизвестный исход")
        require(row["verification_status"] in STATUSES, where, "неизвестный статус проверки")
        check_url(row["source_url"], where)
        requirements = read_json(row["requirements_json"], where)
        require(isinstance(requirements, dict) and set(requirements) == set(REQUIREMENTS), where, "неверные поля условий")
        for field in REQUIREMENTS:
            values = requirements[field]
            require(isinstance(values, list), where, f"{field} должен быть массивом")
            for value in values:
                check_key(value, f"{where} {field}")
        row["requirements_json"] = json.dumps(
            {field: requirements[field] for field in REQUIREMENTS}, ensure_ascii=False, separators=(",", ":"),
        )


def validate_notes(path, tables):
    notes = read_json(path.read_text(encoding="utf-8"), path)
    require(
        isinstance(notes, dict) and set(notes) == {"catalog_version", *NOTE_TABLES}
        and nonempty(notes["catalog_version"]),
        path, "неверная структура заметок или отсутствует версия",
    )
    for section, table in NOTE_TABLES.items():
        rows = tables[table]
        entries = notes[section]
        where = f"{path} {section}"
        require(isinstance(entries, dict) and entries.keys() == rows.keys(), where, "заметки и CSV содержат разные ключи")
        for key, note in entries.items():
            entry = f"{where}.{key}"
            row = rows[key]
            allowed = NOTE_FIELDS.copy()
            if section == "rules" and row["outcome"] == "retrofit_required":
                allowed.add("retrofit_note")
            require(isinstance(note, dict) and NOTE_FIELDS <= note.keys() <= allowed, entry, "неверные поля заметки")
            require(isinstance(note["note"], str), entry, "note должна быть строкой")
            require("retrofit_note" not in note or nonempty(note["retrofit_note"]), entry, "неверное описание дооснащения")
            status = note["verification_status"]
            url = note["source_url"]
            require(status in STATUSES, entry, "неизвестный статус проверки")
            require(nonempty(url), entry, "пустой URL")
            check_url(url, entry)
            require(url == row.get("source_url", url), entry, "URL не совпадает с CSV")
            require(status == row.get("verification_status", status), entry, "статус не совпадает с CSV")
            date = note["verified_at"]
            if date is not None:
                require(isinstance(date, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z", date), entry, "ожидается время ISO 8601 UTC")
                try:
                    datetime.fromisoformat(date)
                except ValueError as exc:
                    raise ValueError(f"{entry}: некорректная дата") from exc
    return notes


def read_staging(folder, brand):
    tables = {table: read_csv(folder / f"{table}.csv", table) for table in COLUMNS}
    validate_rows(folder, brand, tables)
    return tables, validate_notes(folder / "source_notes.json", tables)


def read_approved(path):
    approved = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        key = line.strip()
        if not key:
            continue
        where = f"{path}:{number}"
        require(FEATURE_KEY.fullmatch(key), where, "ожидается один feature_key в строке")
        require(key not in approved, where, f"повтор допуска {key!r}")
        approved.add(key)
    require(approved, path, "список допуска пуст")
    return approved


def merge_catalog(bmw, mini, approved):
    bmw_tables, bmw_notes = bmw
    mini_tables, mini_notes = mini
    tables = {"categories": bmw_tables["categories"]}
    notes = {section: {} for section in NOTE_TABLES}
    source_keys = bmw_tables["features"].keys() | mini_tables["features"].keys()
    require(approved <= source_keys, "approved_features.txt", f"нет в staging: {', '.join(sorted(approved - source_keys))}")
    for table in ("car_models", "compatibility"):
        duplicates = bmw_tables[table].keys() & mini_tables[table].keys()
        require(not duplicates, f"{table}.csv", f"повтор между марками: {', '.join(sorted(duplicates))}")
        tables[table] = bmw_tables[table] | mini_tables[table]
    all_car_notes = bmw_notes["cars"] | mini_notes["cars"]
    excluded_cars = sorted(
        key for key, note in all_car_notes.items() if note["verification_status"] != "verified"
    )
    notes["cars"] = {key: note for key, note in all_car_notes.items() if key not in excluded_cars}
    tables["car_models"] = {key: tables["car_models"][key] for key in notes["cars"]}
    tables["compatibility"] = {
        key: row for key, row in tables["compatibility"].items()
        if row["feature_key"] in approved and row["car_key"] in tables["car_models"]
    }
    rule_notes = bmw_notes["rules"] | mini_notes["rules"]
    notes["rules"] = {key: rule_notes[key] for key in tables["compatibility"]}
    features = {}
    for key in sorted(approved):
        options = [
            (brand, tables["features"][key], source_notes["features"][key])
            for brand, (tables, source_notes) in (("BMW", bmw), ("MINI", mini))
            if key in tables["features"]
        ]
        primary, *alternatives = options
        _, row, note = primary
        row, note = row.copy(), note.copy()
        for brand, variant, variant_note in alternatives:
            fields = ("category_key", "implementation_type", "price_min", "price_max", "complexity")
            differences = [field for field in fields if row[field] != variant[field]]
            require(not differences, f"features.csv {key}", f"несовпадающие поля BMW/MINI: {', '.join(differences)}")
            require(key != "seat_climate_memory", f"features.csv {key}", "смысл функции различается у BMW и MINI")
            date = variant_note["verified_at"] or "дата проверки отсутствует"
            note["note"] += (
                f" {brand}, исходная карточка «{variant['name']}»: {variant['description']} "
                f"Источник {variant['source_url']} ({variant_note['verification_status']}, {date}). "
                f"{variant_note['note']}"
            )
        if alternatives and key in SHARED_TEXT:
            note["note"] = f"Исходная карточка BMW «{row['name']}»: {row['description']} {note['note']}"
            row["name"], row["description"] = SHARED_TEXT[key]
        features[key] = row
        notes["features"][key] = note
    tables["features"] = features
    return tables, notes, len(source_keys - approved), excluded_cars


def conflict_gaps(tables):
    by_pair = defaultdict(list)
    for row in tables["compatibility"].values():
        pair = row["car_key"], row["feature_key"]
        bounds_for_rule = bounds(row, row["rule_key"], tables["car_models"][row["car_key"]])
        by_pair[pair].append((row, bounds_for_rule, json.loads(row["requirements_json"])))
    gaps = []
    for rules in by_pair.values():
        for index, (left, (left_start, left_end), left_conditions) in enumerate(rules):
            for right, (right_start, right_end), right_conditions in rules[index + 1:]:
                if left["verification_status"] != "verified" or right["verification_status"] != "verified":
                    continue
                if left["outcome"] == right["outcome"] or max(left_start, right_start) > min(left_end, right_end):
                    continue
                if any(
                    left_conditions[field] and right_conditions[field]
                    and set(left_conditions[field]).isdisjoint(right_conditions[field])
                    for field in ("head_units_any", "regions_any")
                ):
                    continue
                gaps.append(
                    f"Возможный конфликт исходов: {left['rule_key']} и {right['rule_key']}. "
                    "Применимость и приоритет запрета определяет A07."
                )
    return sorted(gaps)


def smoke_catalog(tables, notes):
    all_rules = [
        row for row in tables["compatibility"].values() if row["car_key"] in SMOKE_CARS
    ]
    selected = set()
    for car in SMOKE_CARS:
        in_scope = {row["feature_key"] for row in all_rules if row["car_key"] == car}
        ordered = [key for key in SMOKE_PREFERRED if key in in_scope]
        if len(ordered) < 3:
            ordered.extend(sorted(in_scope - set(ordered)))
        selected.update(ordered[:3])
    small = {
        "car_models": {car: tables["car_models"][car] for car in SMOKE_CARS},
        "categories": tables["categories"],
        "features": {key: tables["features"][key] for key in selected},
        "compatibility": {row["rule_key"]: row for row in all_rules if row["feature_key"] in selected},
    }
    small_notes = {
        section: {key: notes[section][key] for key in small[table]}
        for section, table in NOTE_TABLES.items()
    }
    return small, small_notes


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def coverage_gaps(tables):
    rules = tables["compatibility"].values()
    statuses = Counter(rule["verification_status"] for rule in rules)
    by_car = {rule["car_key"] for rule in rules}
    gaps = []
    no_rules = sorted(tables["car_models"].keys() - by_car)
    if no_rules:
        gaps.append(f"Кузова без правил допущенных функций: {', '.join(no_rules)}.")
    no_verified = sorted(by_car - {rule["car_key"] for rule in rules if rule["verification_status"] == "verified"})
    if no_verified:
        gaps.append(f"Кузова без подтверждённых правил: {', '.join(no_verified)}.")
    if statuses["unverified"] or statuses["conflict"]:
        gaps.append(
            f"Правила вне подтверждённого охвата: unverified — {statuses['unverified']}, "
            f"conflict — {statuses['conflict']}."
        )
    return gaps + conflict_gaps(tables)


def snapshot(tables, notes, gaps):
    contents = {}
    files = {}
    for table, fields in COLUMNS.items():
        rows = tables[table]
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        order = CATEGORIES if table == "categories" else sorted(rows)
        writer.writerows(rows[key] for key in order)
        filename = f"{table}.csv"
        data = output.getvalue().encode("utf-8")
        contents[filename] = data
        files[filename] = {"rows": len(rows), "sha256": sha256(data)}
    metadata = {"schema_version": "1", "files": files, "gaps": gaps}
    version = f"a05-{sha256(json_bytes({'manifest': metadata, 'notes': notes}))}"
    contents["source_notes.json"] = json_bytes({"catalog_version": version, **notes})
    contents["data_manifest.json"] = json_bytes({"catalog_version": version, **metadata})
    return contents


def publish(data, snapshots):
    # Validate all destinations before changing either snapshot.
    for destination, contents in snapshots:
        for folder in (destination, *destination.parents):
            if folder == data:
                break
            require(
                not folder.is_symlink() and (not folder.exists() or folder.is_dir()),
                folder, "ожидается каталог выпуска",
            )
        for filename in contents:
            target = destination / filename
            require(
                not target.is_symlink() and (not target.exists() or target.is_file()),
                target, "ожидается обычный файл выпуска",
            )

    with tempfile.TemporaryDirectory(prefix=".a05-", dir=data) as temporary:
        root = Path(temporary)
        pending = []
        for index, (destination, contents) in enumerate(snapshots):
            staged = root / str(index)
            staged.mkdir()
            for filename, payload in contents.items():
                target = destination / filename
                source = staged / filename
                source.write_bytes(payload)
                backup = None
                if target.exists():
                    backup = staged / f"{filename}.previous"
                    backup.write_bytes(target.read_bytes())
                pending.append((source, target, backup))

        replaced = []
        try:
            for destination, _ in snapshots:
                destination.mkdir(parents=True, exist_ok=True)
            for source, target, backup in pending:
                source.replace(target)
                replaced.append((target, backup))
        except OSError as error:
            rollback_errors = []
            for target, backup in reversed(replaced):
                try:
                    if backup is None:
                        target.unlink()
                    else:
                        backup.replace(target)
                except OSError as rollback_error:
                    rollback_errors.append(str(rollback_error))
            if rollback_errors:
                details = "; ".join(rollback_errors)
                raise OSError(f"{error}. Ошибки отката: {details}") from error
            raise


def main():
    data = Path(__file__).resolve().parent / "data"
    approved = read_approved(data / "approved_features.txt")
    staging = data / "staging"
    bmw = read_staging(staging / "bmw", "BMW")
    mini = read_staging(staging / "mini", "MINI")
    tables, notes, excluded, excluded_cars = merge_catalog(bmw, mini, approved)
    for car in SMOKE_CARS:
        require(car in tables["car_models"], "staging", f"для фикстуры нужен кузов с подтверждённым охватом лет: {car}")
    small, small_notes = smoke_catalog(tables, notes)
    gaps = [
        f"Охват выпуска: кузовов — {len(tables['car_models'])}, функций — {len(tables['features'])}. "
        "Цель ТЗ: 40–70 кузовов, 150–300 функций.",
        f"Функции без допуска A05 оставлены в staging вместе с правилами: {excluded}.",
        "Охват годов и проверка правил унаследованы из staging. Различия по рынкам, блокам и ПО покрыты частично.",
    ]
    if excluded_cars:
        gaps.append(
            f"Кузова без подтверждённых границ лет и их правила оставлены в staging: "
            f"{', '.join(excluded_cars)}."
        )
    raw = snapshot(tables, notes, gaps + coverage_gaps(tables))
    fixture = snapshot(
        small, small_notes,
        ["Подмножество выпуска BMW:G20 и MINI:F56 для smoke-тестов."]
        + coverage_gaps(small),
    )
    publish(data, [(data / "raw", raw), (data / "fixtures" / "catalog", fixture)])
    for name, catalog in (("raw", tables), ("fixtures/catalog", small)):
        print(f"{name}: " + ", ".join(f"{key}={len(catalog[key])}" for key in COLUMNS))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error) as error:
        print(f"A05: {error}", file=sys.stderr)
        sys.exit(1)
