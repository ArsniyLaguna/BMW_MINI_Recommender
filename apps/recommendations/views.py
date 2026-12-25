from collections import defaultdict
import sqlite3

from django.db import DatabaseError
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from apps.catalog.models import Category, CompatibilityRule
from apps.vehicles.services.catalog_vin import decode_catalog_vin
from ml.storage import ROOT, read

from .forms import ALGORITHMS, SelectionForm, label
from .services.catalog_release import CatalogReleaseError, _CATEGORIES
from .services.service import get_recommendations
from .services.sqlite_catalog import open_catalog


def catalog():
    with open_catalog() as db:
        models = dict(sorted(db.models().items()))
    categories = dict(Category.objects.order_by("name").values_list("category_key", "name"))
    if not models or set(categories) != set(_CATEGORIES):
        raise CatalogReleaseError("Incomplete catalog")
    requirements = defaultdict(set)
    by_body = defaultdict(set)
    for key, groups in CompatibilityRule.objects.values_list("car_id", "requirements_json"):
        for group, codes in groups.items():
            requirements[group].update(codes)
            by_body[key].update(codes)
    return models, categories, requirements, {k: sorted(v) for k, v in by_body.items()}


def present(result, algorithm, demo):
    if algorithm == "knn" and not demo and result["status"] == "ok":
        result["message"] = "Для KNN нужна история оценок. Нажмите «Загрузить пример KNN» в разделе выбора алгоритма."
    for row in result["recommendations"]:
        row["points"] = round(row["score"] * 100)
    for row in result["unknown"]:
        row["alternatives"] = [
            " + ".join(label(code) for codes in rule["missing"].values() for code in codes)
            for rule in row.get("requirements", [])
        ]
    return result


@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("vin")
@never_cache
def home(request):
    try:
        models, categories, requirements, by_body = catalog()
    except (DatabaseError, sqlite3.Error, CatalogReleaseError, ValueError, KeyError):
        return render(request, "home.html", {"error": "Каталог временно недоступен. Повторите позже."})

    action = request.POST.get("action", "rank") if request.method == "POST" else None
    ctx = {"models": models, "by_body": by_body, "algorithms": ALGORITHMS}
    initial = {}
    if action == "vin":
        decoded = decode_catalog_vin(request.POST.get("vin", ""), models)
        ctx["vin_message"] = decoded["message"]
        if decoded.get("model_year"):
            initial["year"] = decoded["model_year"]
        if decoded.get("car_key"):
            initial["car_key"] = decoded["car_key"]
            ctx["match"] = models[decoded["car_key"]]["name"]
    elif action == "demo":
        try:
            demo = read(ROOT / "demo.json")
            car = demo["car"]
            initial = {**demo["preferences"], "car_key": car["car_key"], "year": car["year"],
                       "head_unit": car["head_unit"], "algorithm": "knn",
                       **{"eq_" + k: str(int(v)) for k, v in car["equipment"].items()}}
            ctx["demo"] = True
            ctx["result"] = get_recommendations(car, demo["preferences"], "knn",
                                                 history=demo["history"], limit=10)
        except (OSError, ValueError, KeyError):
            ctx["error"] = "Синтетический пример недоступен. Выберите другой алгоритм."

    form = SelectionForm(models, categories, requirements,
                         data=request.POST if action == "rank" else None, initial=initial)
    if action == "rank" and form.is_valid():
        ctx["result"] = get_recommendations(*form.payload(), history=None, limit=10)
    if "result" in ctx:
        key = form["algorithm"].value()
        ctx["result"] = present(ctx["result"], key, ctx.get("demo"))
        ctx["method"] = ALGORITHMS[key][0]
    ctx.update(form=form, interests=[form[k] for k in categories],
               equipment=[form["eq_" + k] for k in form.equipment])
    return render(request, "home.html", ctx)
