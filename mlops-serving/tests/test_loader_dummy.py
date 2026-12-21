from app.model_loader import load_predictor


def test_model_uri_dummy_uses_dummy_predictor(monkeypatch):
    monkeypatch.setenv("MODEL_URI", "dummy")
    assert load_predictor().version.startswith("dummy")