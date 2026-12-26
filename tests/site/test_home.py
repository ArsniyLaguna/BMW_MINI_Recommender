from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from apps.vehicles.services import vin
from ml.storage import ROOT, read

pytestmark = pytest.mark.django_db
VIN = "WBA12345678901234"
DEMO = read(ROOT / "demo.json")


@pytest.fixture
def catalog(monkeypatch):
    monkeypatch.delenv("BMW_MINI_CATALOG_DB", raising=False)
    monkeypatch.setenv("ML_MODEL_VERSION", "v1")
    call_command("import_catalog", path=str(ROOT / "data/raw"), verbosity=0)


@pytest.fixture
def data():
    return dict(action="rank", car_key="BMW:G20", year=2021, head_unit="HU_NBT_EVO",
                eq_ecu_kombi_ct_rd1="1", eq_alarm_system="0", algorithm="catboost",
                **DEMO["preferences"])


def test_entry(client, catalog):
    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert b'name="vin"' in response.content and b'name="car_key"' in response.content
    assert b'MINI:F56' in response.content
    assert response.content.count(b'type="range"') == 7
    assert Client(enforce_csrf_checks=True).post("/", {"action": "vin", "vin": VIN}).status_code == 403


def test_catalog_missing(client):
    assert "Каталог временно недоступен" in client.get("/").content.decode()


@pytest.mark.parametrize("reply,expected", [
    ({"Make": "BMW", "Model": "330i", "BodyClass": "Sedan", "ModelYear": "2021",
      "ErrorCode": "0"}, "Подтвердите кузов"),
    ({"Make": "BMW", "ModelYear": "2021"}, "неполные данные"),
    (None, "временно недоступна"),
])
def test_decode(client, catalog, reply, expected, caplog, monkeypatch):
    from collections import OrderedDict, deque
    monkeypatch.setattr(vin, "_cache", OrderedDict())
    monkeypatch.setattr(vin, "_request_times", deque())
    with patch.object(vin, "_request_values", return_value=reply) as transport:
        response = client.post("/", {"action": "vin", "vin": VIN})
        transport.assert_called_once_with(VIN, None)
    html = response.content.decode()
    assert expected in html and 'name="car_key"' in html
    assert VIN not in html + caplog.text + response.wsgi_request.get_full_path()
    assert "sessionid" not in response.cookies
    if reply and reply.get("Model"):
        assert response.context["form"]["car_key"].value() == "BMW:G20"
        assert response.context["form"]["year"].value() == 2021


@pytest.mark.parametrize("change", [{"year": 2011}, {"year": "abc"}, {"comfort": 2},
                                     {"algorithm": "hybrid"}, {"car_key": "unknown"}])
def test_invalid(client, catalog, data, change):
    with patch("apps.recommendations.views.get_recommendations") as service:
        response = client.post("/", data | change)
        assert response.context["form"].errors
        service.assert_not_called()


@pytest.mark.parametrize("algorithm", ["baseline", "content", "knn", "catboost"])
def test_routing(client, catalog, data, algorithm):
    result = dict(status="ok", message="", recommendations=[], unknown=[])
    with patch("apps.recommendations.views.get_recommendations", return_value=result) as service:
        response = client.post("/", data | {"algorithm": algorithm})
        car, prefs, method = service.call_args.args
        assert car == dict(car_key="BMW:G20", year=2021, head_unit="HU_NBT_EVO", sa_codes=None,
                           equipment={"ecu_kombi_ct_rd1": True, "alarm_system": False})
        assert prefs == DEMO["preferences"] and method == algorithm
        assert service.call_args.kwargs == {"history": None, "limit": 10}
    assert ("Для KNN нужна история" if algorithm == "knn" else "Подходящих функций пока нет") in response.content.decode()


def test_unavailable(client, catalog, data):
    with patch("ml.inference.recommend", side_effect=FileNotFoundError):
        response = client.post("/", data)
    assert response.context["result"]["status"] == "algorithm_unavailable"
    assert "недоступны" in response.content.decode()


def test_unknown(client, catalog, data):
    response = client.post("/", dict(data, head_unit="", eq_ecu_kombi_ct_rd1="", eq_alarm_system=""))
    assert "Требуется уточнение" in response.content.decode()
    assert "Проверьте:" in response.content.decode()


def test_demo_payload(client, catalog):
    with patch("apps.recommendations.views.get_recommendations",
               return_value=dict(status="ok", recommendations=[], unknown=[])) as service:
        response = client.post("/", {"action": "demo"})
        service.assert_called_once_with(DEMO["car"], DEMO["preferences"], "knn",
                                        history=DEMO["history"], limit=10)
        assert "синтетического профиля" in response.content.decode()


@pytest.mark.skipif(not (ROOT / "artifacts/v1/catboost.cbm").exists(), reason="v1 required")
@pytest.mark.parametrize("algorithm", ["baseline", "content", "knn", "catboost"])
def test_real_v1(client, catalog, data, algorithm):
    payload = {"action": "demo"} if algorithm == "knn" else dict(data, algorithm=algorithm)
    response = client.post(reverse("home"), payload)
    result = response.context["result"]
    assert response.status_code == 200 and result["status"] == "ok"
    cards = result["recommendations"]
    assert 0 < len(cards) <= 10
    assert all(0 <= c["score"] <= 1 and c["reason"] for c in cards)
    assert [c["score"] for c in cards] == sorted((c["score"] for c in cards), reverse=True)
    assert response.content.count(b'class="recommendation"') == len(cards)
    assert not {c["feature_key"] for c in cards}.intersection(c["feature_key"] for c in result["unknown"])


@pytest.mark.parametrize("reply,values", [
    ({"Make": "BMW", "Model": "330i", "BodyClass": "Sedan/Saloon", "ErrorCode": "1",
      "ModelYear": "2021", "FuelTypePrimary": "Gasoline", "DisplacementL": "2.0"},
     ["BMW", "330i", "Седан", "2021", "G20", "Бензин", "2 л"]),
    ({"Make": "BMW", "Model": "330i", "BodyClass": "Sedan/Saloon"},
     ["BMW", "330i", "не определён", "F30, G20"]),
    ({"Make": "MINI", "Model": "Hardtop", "Doors": "3", "Series": "Cooper"},
     ["MINI", "Hardtop", "Cooper", "F56, F66"]),
    ({"Make": "MINI", "Model": "Hardtop", "ModelYear": "2021", "ErrorCode": "7"},
     ["MINI", "Hardtop", "2021", "F55, F56"]),
    ({"BodyClass": "Coupe", "PlantCity": "MUNICH"}, ["Купе", "MUNICH"]),
])
def test_partial_vin_details(client, catalog, reply, values, monkeypatch):
    from collections import OrderedDict, deque
    monkeypatch.setattr(vin, "_cache", OrderedDict())
    monkeypatch.setattr(vin, "_request_times", deque())
    with patch.object(vin, "_request_values", return_value=reply):
        response = client.post("/", {"action": "vin", "vin": VIN})
    html = response.content.decode()
    for value in values:
        assert f"<dd>{value}</dd>" in html
    assert not response.context["form"]["car_key"].value()
    assert response.context["form"]["year"].value() == (int(reply["ModelYear"]) if "ModelYear" in reply else None)
    assert VIN not in html



def test_vin_catalog_fills_missing_mini_data(client, catalog, monkeypatch):
    from collections import OrderedDict, deque

    monkeypatch.setattr(vin, "_cache", OrderedDict())
    monkeypatch.setattr(vin, "_request_times", deque())
    mini_vin = "WMW41DH0000000000"
    with patch.object(vin, "_request_values", return_value={"Make": "MINI", "ModelYear": "2024", "ErrorCode": "14"}):
        response = client.post("/", {"action": "vin", "vin": mini_vin})
    html = response.content.decode()
    for value in ("MINI", "Cooper", "F56", "B36C", "2024"):
        assert f"<dd>{value}</dd>" in html
    assert mini_vin not in html
    assert 'type="file"' not in html
    assert "Точная дата сборки и заводские опции" in html
