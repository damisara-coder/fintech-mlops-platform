"""P3.9 : un modèle annoncé mais illisible doit bloquer le démarrage (sauf repli explicite)."""
import pytest

from app.model_loader import load_predictor


def test_missing_model_file_fails_loudly(monkeypatch, tmp_path):
    monkeypatch.setenv("MODEL_URI", str(tmp_path / "absent.joblib"))
    with pytest.raises(Exception):
        load_predictor()


def test_corrupt_model_file_fails_loudly(monkeypatch, tmp_path):
    bad = tmp_path / "model.joblib"
    bad.write_bytes(b"ceci n'est pas un modele")
    monkeypatch.setenv("MODEL_URI", str(bad))
    with pytest.raises(Exception):
        load_predictor()


def test_dummy_fallback_only_when_enabled(monkeypatch, tmp_path):
    monkeypatch.setenv("MODEL_URI", str(tmp_path / "absent.joblib"))
    monkeypatch.setenv("MODEL_FALLBACK_DUMMY", "true")
    assert load_predictor().version.startswith("dummy")