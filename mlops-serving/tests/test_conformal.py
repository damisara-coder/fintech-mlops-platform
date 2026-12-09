import numpy as np

from app.model_loader import DEFAULT_COLUMNS, SklearnPredictor
from app.schemas import PredictRequest


class FixedModel:
    def __init__(self, p):
        self.p = p

    def predict_proba(self, df):
        return np.array([[1 - self.p, self.p]])


def _req():
    return PredictRequest(tx_id="TX-1", features={c: 0.0 for c in DEFAULT_COLUMNS})


def _predict(p, conformal):
    return SklearnPredictor(FixedModel(p), "test", DEFAULT_COLUMNS, conformal).predict(_req())


CONF = {"method": "lac", "alpha": 0.05, "qhat": 0.9}


def test_inside_band_is_uncertain():
    out = _predict(0.5, CONF)
    assert out["is_uncertain"] is True
    assert out["interval"] == [0.09999999999999998, 0.9] or out["interval"] == [0.1, 0.9]


def test_outside_band_is_certain():
    assert _predict(0.97, CONF)["is_uncertain"] is False
    assert _predict(0.02, CONF)["is_uncertain"] is False


def test_without_conformal_keeps_placeholder():
    out = _predict(0.5, None)
    assert out["interval"] == [0.5, 0.5]