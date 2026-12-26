"""Resolve the vehicle using reported vPIC fields and the catalogue year ranges."""

import re

from .vin import decode_vin


_MINI_BODIES = {
    ("clubman", None): {"F54"},
    ("countryman", None): {"F60"},
    ("convertible", None): {"F57", "F67"},
    ("hatch", 2): {"F56", "F66"},
    ("hatch", 4): {"F55", "F65"},
}
_CHASSIS = r"\b[EFGRUI]\d{2}\b"


def _mini_bodies(model, body_class, doors):
    text = f"{model} {body_class}"
    for family in ("clubman", "countryman", "convertible"):
        if family in text:
            return _MINI_BODIES[family, None]
    if not re.search(r"hardtop|hatch", text):
        return set()
    # vPIC generally reports side doors. Model text may count the liftgate.
    by_label = {2 if count in ("2", "3") else 4
                for count in re.findall(r"\b([2345])\s*-?\s*(?:door|dr)", text)}
    by_number = {"2": 2, "3": 2, "4": 4, "5": 4}.get(doors)
    if by_number is not None:
        by_label.add(by_number)
    if not by_label and not doors:
        return _MINI_BODIES["hatch", 2] | _MINI_BODIES["hatch", 4]
    if len(by_label) != 1:
        return set()
    return _MINI_BODIES["hatch", by_label.pop()]


def _bmw_model_matches(model, body_class, catalog_name):
    name = catalog_name.lower().removeprefix("bmw ")
    series = re.match(r"(\d) series\b", name)
    if series:
        digit = series[1]
        if not re.match(rf"(?:{digit} series\b|(?:m\s*)?{digit}\d{{2}}[a-z]*)", model):
            return False
        # A series name alone is shared by body styles outside our catalogue.
        for style in ("gran coupe", "gran turismo", "coupe", "sedan"):
            if style in f"{model} {body_class}":
                return name == f"{digit} series {style}"
        return False
    return re.match(rf"{re.escape(name.split()[0])}\b", model) is not None


def decode_catalog_vin(vin, models_by_key, model_year=None):
    """Return a catalogue key only when the decoded evidence identifies one body."""
    data = decode_vin(vin, model_year, include_body=True)
    return match_decoded_vehicle(data, models_by_key)


def match_decoded_vehicle(data, models_by_key):
    result = dict(data, car_key=None)
    if data["status"] not in ("ok", "partial") or not data["brand"]:
        return result

    model = (data["model"] or "").lower().removeprefix(data["brand"].lower() + " ")
    body_class = (data.get("body_class") or "").lower()
    codes = set(re.findall(_CHASSIS, f"{model} {data.get('series') or ''} {data.get('type_chassis') or ''}".upper()))
    year = data["model_year"]
    models = [
        row for row in models_by_key.values()
        if row["brand"] == data["brand"] and (not year or row["year_from"] <= year <= row["year_to"])
    ]
    if codes:
        matches = [row for row in models if codes == {row["chassis"]}]
    elif data["brand"] == "MINI":
        bodies = _mini_bodies(model, body_class, data.get("doors"))
        matches = [row for row in models if row["chassis"] in bodies]
    else:
        matches = [row for row in models if _bmw_model_matches(model, body_class, row["name"])]

    # Suggestions need manual confirmation whenever vPIC reported a warning.
    if data["status"] == "partial" or len(matches) > 1:
        result["suggestions"] = sorted(row["chassis"] for row in matches)
        if data["status"] == "partial":
            return result
    if len(matches) == 1:
        row = matches[0]
        return dict(result, car_key=row["car_key"], chassis=row["chassis"],
                    message="Подтвердите кузов, год и оборудование автомобиля.")
    message = (
        "По данным VIN подходят несколько кузовов. Уточните кузов вручную."
        if matches else "По данным VIN кузов определить не удалось. Выберите кузов вручную."
    )
    return dict(result, status="partial", message=message)
