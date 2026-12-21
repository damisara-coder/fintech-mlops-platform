"""Cas golden de P2.9 sur app/explain.py (contrat d'explicabilité, section 3).
Ignores si model.joblib est absent (non versionne)."""
import json
from pathlib import Path

import joblib
import pytest
from fastapi.testclient import TestClient

from app.explain import explain
from app.main import app

ROOT = Path(__file__).resolve().parents[2] / "ml-research" / "artifacts"
ART = ROOT / "explainability"
MODEL = ROOT / "champion" / "model.joblib"

PARAMS = json.loads((ART / "explain_params.json").read_text(encoding="utf-8"))
CASES = json.loads((ART / "explain_golden_cases.json").read_text(encoding="utf-8"))["cases"]


@pytest.fixture(scope="module")
def pipe():
    return joblib.load(MODEL)


@pytest.mark.skipif(not MODEL.exists(), reason="model.joblib absent (non versionne)")
@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_explain_golden(pipe, case):
    out, exp = explain(pipe, case["features"], PARAMS), case["expected"]
    assert [f["feature"] for f in out["shap_factors"]] == [f["feature"] for f in exp["shap_factors"]]
    assert [f["type"] for f in out["shap_factors"]] == [f["type"] for f in exp["shap_factors"]]
    for a, b in zip(out["factors"], exp["factors"]):
        assert a["c"] == pytest.approx(b["c"], abs=1e-4)


def test_explain_unavailable_without_real_model(monkeypatch):
    monkeypatch.delenv("MODEL_URI", raising=False)
    monkeypatch.delenv("EXPLAIN_PARAMS", raising=False)
    feats = {f"V{i}": 0.0 for i in range(1, 29)}
    feats["Amount"] = 1.0
    with TestClient(app) as client:
        r = client.post("/explain", json={"tx_id": "T", "features": feats})
    assert r.status_code == 503