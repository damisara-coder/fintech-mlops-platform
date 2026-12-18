"""Test de bout en bout du champion : model.joblib + incertitude, sur les echantillons de P2.
Ignore si model.joblib est absent (il n'est pas versionne dans Git)."""
import json
from pathlib import Path

import pytest

from app.model_loader import _load_local
from app.schemas import PredictRequest
from app.uncertainty import decision

PKG = Path(__file__).resolve().parents[2] / "ml-research" / "artifacts" / "champion"
MODEL = PKG / "model.joblib"

pytestmark = pytest.mark.skipif(not MODEL.exists(), reason="model.joblib absent (non versionne)")

TOL = 1e-5


@pytest.fixture(scope="module")
def predictor():
    return _load_local(MODEL)


def _req(features, columns):
    return PredictRequest(tx_id="TX-TEST", features={k: features[k] for k in columns})


def test_metadata_comes_from_meta_json(predictor):
    assert predictor.version == "fraud-xgboost-1.0.0"
    assert len(predictor.columns) == 29
    assert predictor.uncertainty_params


def test_verification_sample_matches_p2(predictor):
    sample = json.loads((PKG / "verification_sample.json").read_text(encoding="utf-8"))["cases"]
    bad = []
    for i, c in enumerate(sample):
        out = predictor.predict(_req(c["features"], predictor.columns))
        exp = c["expected"]
        same = (
            out["is_uncertain"] == exp["is_uncertain"]
            and out["prediction"] == exp["prediction"]
            and abs(out["probability"] - exp["probability"]) < TOL
            and abs(out["uncertainty_score"] - exp["uncertainty_score"]) < TOL
            and all(abs(a - b) < TOL for a, b in zip(out["interval"], exp["interval"]))
        )
        if not same:
            bad.append(i)
    assert not bad, f"{len(bad)}/{len(sample)} cas differents, premiers indices : {bad[:5]}"


def test_demo_transactions_give_expected_decisions(predictor):
    demos = json.loads((PKG / "demo_transactions.json").read_text(encoding="utf-8"))["transactions"]
    rule = predictor.uncertainty_params["decision_rule"]
    for d in demos:
        out = predictor.predict(_req(d["features"], predictor.columns))
        got = decision(out["probability"], out["is_uncertain"], rule)
        assert got == d["expected"]["decision"], d["scenario"]