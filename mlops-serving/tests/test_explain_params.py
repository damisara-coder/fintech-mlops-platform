import json

from app.main import _load_explain_params

PARAMS = {"top_k": 7, "input_columns": ["V1"]}


def _write(path):
    path.write_text(json.dumps(PARAMS), encoding="utf-8")


def test_explain_params_from_env_variable(monkeypatch, tmp_path):
    f = tmp_path / "custom.json"
    _write(f)
    monkeypatch.setenv("EXPLAIN_PARAMS", str(f))
    assert _load_explain_params() == PARAMS


def test_explain_params_next_to_local_model(monkeypatch, tmp_path):
    _write(tmp_path / "explain_params.json")
    monkeypatch.setenv("MODEL_URI", str(tmp_path / "model.joblib"))
    assert _load_explain_params() == PARAMS


def test_explain_params_from_registry_run(monkeypatch):
    monkeypatch.setenv("MODEL_URI", "models:/fraud-model@production")
    monkeypatch.setattr("app.model_loader._resolve_mlflow", lambda uri: ("fraud-model-v2", "RUN1"))
    monkeypatch.setattr(
        "app.model_loader._download_json",
        lambda run_id, name: PARAMS if (run_id, name) == ("RUN1", "explain_params.json") else {},
    )
    assert _load_explain_params() == PARAMS


def test_explain_params_absent_returns_none(monkeypatch):
    monkeypatch.setenv("MODEL_URI", "dummy")
    assert _load_explain_params() is None