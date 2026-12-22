"""P3.9 : cas limites de /predict, pannes simulées, administration et métriques."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from app.main import app

FEATURES = {f"V{i}": 0.0 for i in range(1, 29)} | {"Amount": 12.4}
VALID = {"tx_id": "TX-1", "features": FEATURES}
JSON_HEADERS = {"Content-Type": "application/json"}


def _raw_body(field, literal):
    """Corps JSON brut : `json=` refuserait ou transformerait NaN / Infinity."""
    body = json.dumps(VALID)
    old = f'"{field}": {FEATURES[field]}'
    assert old in body
    return body.replace(old, f'"{field}": {literal}')


@pytest.mark.parametrize("field", ["V1", "V14", "Amount"])
@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_non_finite_values_are_rejected_with_422(field, literal):
    with TestClient(app) as c:
        r = c.post("/predict", content=_raw_body(field, literal), headers=JSON_HEADERS)
    assert r.status_code == 422
    assert all("input" not in e for e in r.json()["detail"])


def test_amount_zero_and_large_amounts_are_accepted():
    with TestClient(app) as c:
        for amount in (0.0, 1e6):
            r = c.post("/predict", json={**VALID, "features": {**FEATURES, "Amount": amount}})
            assert r.status_code == 200
            assert 0.0 <= r.json()["probability"] <= 1.0


def test_extreme_but_finite_features_stay_valid():
    with TestClient(app) as c:
        r = c.post("/predict", json={**VALID, "features": {**FEATURES, "V14": -1e6, "V17": 1e6}})
    assert r.status_code == 200
    assert 0.0 <= r.json()["probability"] <= 1.0


@pytest.mark.parametrize("kwargs", [
    {"content": "{not json", "headers": JSON_HEADERS},
    {"content": "", "headers": JSON_HEADERS},
    {"json": {**VALID, "tx_id": 123}},
    {"json": {**VALID, "tx_id": ""}},
])
def test_malformed_requests_return_422(kwargs):
    with TestClient(app) as c:
        assert c.post("/predict", **kwargs).status_code == 422


def test_simulated_error_rate_returns_503(monkeypatch):
    monkeypatch.setenv("SIMULATE_ERROR_RATE", "1")
    with TestClient(app) as c:
        r = c.post("/predict", json=VALID)
    assert r.status_code == 503


def test_simulated_delay_slows_the_response(monkeypatch):
    monkeypatch.setenv("SIMULATE_DELAY_MS", "80")
    with TestClient(app) as c:
        t0 = time.perf_counter()
        r = c.post("/predict", json=VALID)
        elapsed = time.perf_counter() - t0
    assert r.status_code == 200
    assert elapsed >= 0.07


def test_admin_reload_is_hidden_by_default():
    with TestClient(app) as c:
        assert c.post("/admin/reload").status_code == 404


def test_admin_reload_when_enabled(monkeypatch):
    monkeypatch.setenv("ENABLE_ADMIN", "true")
    with TestClient(app) as c:
        r = c.post("/admin/reload")
    assert r.status_code == 200
    assert r.json()["status"] == "reloaded"
    assert r.json()["model_version"].startswith("dummy")


def test_metrics_expose_model_version_labels():
    with TestClient(app) as c:
        c.post("/predict", json=VALID)
        text = c.get("/metrics").text
    assert 'predict_by_model_version_total{model_version="dummy-0.2"}' in text
    assert 'model_info{model_version="dummy-0.2"} 1.0' in text