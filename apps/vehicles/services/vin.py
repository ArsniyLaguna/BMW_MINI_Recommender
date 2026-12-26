"""VIN lookup through NHTSA vPIC and an open BMW/MINI type-code catalogue."""

from collections import OrderedDict, deque
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
import json
from pathlib import Path
from math import isfinite
import re
from threading import Lock
from time import monotonic
from urllib.parse import urlencode



_HOST = "vpic.nhtsa.dot.gov"
_ENDPOINT = "/api/vehicles/DecodeVinValues/"
_TIMEOUT = 6
_MAX_RESPONSE_BYTES = 256 * 1024
_CACHE_SECONDS = 24 * 60 * 60
_CACHE_MAX_ENTRIES = 256
_REQUESTS_PER_SECOND = 5
_PROVIDER = "nhtsa_vpic"
_VIN_FORMAT = re.compile(r"[A-HJ-NPR-Z0-9]{17}")
_MESSAGES = {
    "ok": "Подтвердите полученные данные и уточните кузов и оборудование.",
    "partial": "Получены неполные данные. Проверьте их и заполните пропуски ниже.",
    "invalid": "Введите 17 латинских букв и цифр без I, O и Q.",
    "unsupported": "Поддерживаются только автомобили BMW и MINI.",
    "unavailable": "Расшифровка временно недоступна. Введите данные вручную.",
}
_lock = Lock()
_cache = OrderedDict()
_request_times = deque()


def _result(status, **vehicle):
    result = {
        "status": status,
        "provider": _PROVIDER,
        "brand": None,
        "model": None,
        "model_year": None,
        "chassis": None,
        "engine_model": None,
        "fuel_type": None,
        "displacement_l": None,
        "region": None,
        "sa_codes": None,
        "equipment": None,
        "message": _MESSAGES[status],
    }
    result.update(vehicle)
    return result


def _text(value):
    if isinstance(value, str):
        return value.strip() or None
    return None


def _year(value):
    if type(value) is int and 1000 <= value <= 9999:
        return value
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{3}", value.strip()):
        return int(value)
    return None


def _displacement(value):
    if isinstance(value, bool):
        return None
    try:
        litres = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return litres if isfinite(litres) and litres > 0 else None


def _request_values(vin, model_year):
    query = {"format": "json"}
    if model_year is not None:
        query["modelyear"] = model_year
    path = f"{_ENDPOINT}{vin}?{urlencode(query)}"

    answer = _get_json(_HOST, path, {})
    rows = answer.get("Results") if isinstance(answer, dict) else None
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        return rows[0]
    return None


def _get_json(host, path, headers):
    # The origin never changes, including in the case of a redirect response.
    connection = HTTPSConnection(host, timeout=_TIMEOUT)
    try:
        connection.request("GET", path, headers={"Accept": "application/json", **headers})
        response = connection.getresponse()
        if response.status != 200:
            return None
        payload = response.read(_MAX_RESPONSE_BYTES + 1)
        if len(payload) > _MAX_RESPONSE_BYTES:
            return None
        answer = json.loads(payload)
    except (OSError, HTTPException, ValueError, RecursionError):
        return None
    finally:
        connection.close()

    return answer


def _normalize_response(row, include_body=False):
    if row is None:
        return _result("unavailable")
    brand = _text(row.get("Make"))
    model = _text(row.get("Model"))
    year = _year(row.get("ModelYear"))
    if brand is not None:
        brand = brand.upper()
        if brand not in ("BMW", "MINI"):
            return _result("unsupported", brand=brand)
    engine = _text(row.get("EngineModel"))
    fuel = _text(row.get("FuelTypePrimary"))
    displacement = _displacement(row.get("DisplacementL"))
    details = {}
    if include_body:
        details = {
            field: _text(row.get(source))
            for field, source in (
                ("series", "Series"), ("body_class", "BodyClass"), ("doors", "Doors"),
                ("trim", "Trim"), ("drive", "DriveType"), ("cylinders", "EngineCylinders"),
                ("plant_city", "PlantCity"), ("plant_country", "PlantCountry"),
                ("manufacturer", "Manufacturer"),
            )
        }
    if not any((brand, model, year, engine, fuel, displacement, *details.values())):
        return _result("unavailable")

    code = str(row.get("ErrorCode", "")).strip()
    error_text = _text(row.get("ErrorText"))
    clean = code == "0" and (error_text is None or re.match(r"^0(?:\s|$|-)", error_text))
    status = "ok" if clean and brand and model and year else "partial"
    return _result(
        status,
        brand=brand,
        model=model,
        model_year=year,
        engine_model=engine,
        fuel_type=fuel,
        displacement_l=displacement,
        **details,
    )


_TYPE_CODES = json.loads(Path(__file__).with_name("type_codes.json").read_text(encoding="utf-8"))
_TYPE_PREFIXES = {"WBA": "BMW", "WBS": "BMW", "WBY": "BMW", "WMW": "MINI"}


def _add_type_data(vin, data):
    if data["status"] == "unsupported":
        return data
    brand = _TYPE_PREFIXES.get(vin[:3])
    code = vin[3:7]
    entry = _TYPE_CODES.get(code)
    if not entry or brand != entry["brand"] or data["brand"] not in (None, brand):
        return data

    result = dict(data, type_code=code, type_chassis=entry["chassis"], type_lookup=True)
    for field in ("brand", "model", "body_class", "engine_model", "drive"):
        if not result.get(field) and entry.get(field):
            result[field] = entry[field]
    if data["status"] == "unavailable":
        result.update(status="partial", message=_MESSAGES["partial"], provider="type_catalog")
    return result


def decode_vin(vin: str, model_year: int | None = None, *, include_body=False) -> dict:
    """Return decoded values, keeping unreported equipment fields empty."""
    trimmed = vin.strip() if isinstance(vin, str) else ""
    normalized = trimmed.upper()
    if not trimmed.isascii() or not _VIN_FORMAT.fullmatch(normalized):
        return _result("invalid")
    if model_year is not None and (type(model_year) is not int or _year(model_year) is None):
        return _result("invalid", message="Укажите четырёхзначный модельный год.")

    key = sha256(f"{normalized}:{model_year}:{include_body}".encode("ascii")).digest()
    with _lock:
        now = monotonic()
        entry = _cache.get(key)
        if entry is not None:
            expires, result = entry
            if expires > now:
                _cache.move_to_end(key)
                return result.copy()
            del _cache[key]

        while _request_times and _request_times[0] <= now - 1:
            _request_times.popleft()
        if len(_request_times) >= _REQUESTS_PER_SECOND:
            return _result("unavailable")
        _request_times.append(now)

    result = _normalize_response(_request_values(normalized, model_year), include_body)
    if include_body:
        result = _add_type_data(normalized, result)
    if result["status"] in ("ok", "partial"):
        with _lock:
            _cache[key] = (monotonic() + _CACHE_SECONDS, result.copy())
            _cache.move_to_end(key)
            if len(_cache) > _CACHE_MAX_ENTRIES:
                _cache.popitem(last=False)
    return result
