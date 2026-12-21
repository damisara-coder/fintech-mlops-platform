"""Chargement unique du modele (P3). Independant de l'algorithme :
joblib.load (ou MLflow) puis predict_proba, comme demande par P2.

MODEL_URI :
  - vide                              -> DummyPredictor (repli)
  - chemin vers un .joblib            -> modele local ; meta.json et uncertainty.json
                                         sont lus dans le meme dossier
  - models:/fraud-model@production    -> alias du Registry MLflow (meta.json et
                                         uncertainty.json lus dans les artefacts du run)
  - models:/fraud-model/1, runs:/<run_id>/model

Canary (optionnel) : CANARY_URI + CANARY_PERCENT.

Incertitude :
  - avec uncertainty.json (cle "params") : apply(p_raw, params) de P2 (probabilite calibree,
    uncertainty_score, is_uncertain, interval) ; la cle "decision" n'est pas renvoyee,
    la decision reste celle du risk-service ;
  - sans : regle provisoire 1 - |2p - 1| >= UNCERTAINTY_THRESHOLD, interval = [p, p].
"""
import json
import logging
import os
import random
from pathlib import Path

import pandas as pd

from .predictor import DummyPredictor
from .schemas import PredictRequest
from .uncertainty import apply as apply_uncertainty

log = logging.getLogger("model_loader")

DEFAULT_COLUMNS = [f"V{i}" for i in range(1, 29)] + ["Amount"]
UNCERTAINTY_THRESHOLD = float(os.getenv("UNCERTAINTY_THRESHOLD", "0.6"))


class SklearnPredictor:
    """Enveloppe un Pipeline sklearn / XGBoost (ou tout objet avec predict_proba)."""

    def __init__(self, model, version: str, columns: list[str], uncertainty_params: dict | None = None):
        self.model = model
        self.version = version
        self.columns = columns
        self.uncertainty_params = uncertainty_params

    def predict(self, req: PredictRequest) -> dict:
        feats = req.features.model_dump()
        # DataFrame avec les noms exacts, dans l'ordre du modele (exige par P2)
        df = pd.DataFrame([[feats[c] for c in self.columns]], columns=self.columns)
        p_raw = float(self.model.predict_proba(df)[:, 1][0])  # sortie brute, non arrondie

        if self.uncertainty_params:
            out = apply_uncertainty(p_raw, self.uncertainty_params)
            out.pop("decision", None)  # la decision appartient au risk-service
            out["model_version"] = self.version
            return out

        uncertainty = 1 - abs(2 * p_raw - 1)
        return {
            "prediction": int(p_raw >= 0.5),
            "probability": p_raw,
            "uncertainty_score": uncertainty,
            "is_uncertain": uncertainty >= UNCERTAINTY_THRESHOLD,
            "interval": [p_raw, p_raw],
            "model_version": self.version,
        }


class CanaryPredictor:
    """Envoie `percent` % des requetes au modele canary, le reste au modele stable."""

    def __init__(self, stable, canary, percent: float, rng=random.random):
        self.stable = stable
        self.canary = canary
        self.percent = percent
        self.rng = rng

    @property
    def version(self) -> str:
        return self.stable.version

    def predict(self, req: PredictRequest) -> dict:
        target = self.canary if self.rng() * 100 < self.percent else self.stable
        return target.predict(req)


def _read_json(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _load_local(path: Path) -> SklearnPredictor:
    import joblib

    model = joblib.load(path)
    meta = _read_json(path.parent / "meta.json")
    unc = _read_json(path.parent / "uncertainty.json")
    columns = meta.get("input_columns", DEFAULT_COLUMNS)
    version = meta.get("model_version", path.stem)
    if not unc.get("params"):
        log.warning("uncertainty.json absent ou sans 'params' : regle d'incertitude provisoire")
    return SklearnPredictor(model, version, columns, uncertainty_params=unc.get("params"))


def _resolve_mlflow(uri: str):
    """Renvoie (libelle de version, run_id ou None) pour une URI MLflow."""
    from mlflow import MlflowClient

    client = MlflowClient()
    if uri.startswith("models:/"):
        rest = uri[len("models:/"):]
        if "@" in rest:
            name, alias = rest.split("@", 1)
            mv = client.get_model_version_by_alias(name, alias)
            return f"{name}-v{mv.version}", mv.run_id
        name, _, ver = rest.partition("/")
        if ver.isdigit():
            mv = client.get_model_version(name, ver)
            return f"{name}-v{mv.version}", mv.run_id
        return os.getenv("MODEL_VERSION", uri), None
    if uri.startswith("runs:/"):
        return os.getenv("MODEL_VERSION", uri), uri.split("/")[1]
    return os.getenv("MODEL_VERSION", uri), None


def _download_json(run_id: str | None, name: str) -> dict:
    if not run_id:
        return {}
    try:
        import mlflow.artifacts

        path = mlflow.artifacts.download_artifacts(run_id=run_id, artifact_path=name)
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        log.warning("%s introuvable dans le run %s", name, run_id)
        return {}


def _load_mlflow(uri: str) -> SklearnPredictor:
    import mlflow
    import mlflow.sklearn

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    version, run_id = _resolve_mlflow(uri)
    meta = _download_json(run_id, "meta.json")
    unc = _download_json(run_id, "uncertainty.json")
    model = mlflow.sklearn.load_model(uri)
    return SklearnPredictor(
        model, version, meta.get("input_columns", DEFAULT_COLUMNS),
        uncertainty_params=unc.get("params"),
    )


def _load(uri: str):
    if uri.startswith(("models:/", "runs:/")):
        return _load_mlflow(uri)
    return _load_local(Path(uri))


def load_predictor():
    uri = os.getenv("MODEL_URI", "").strip()
    if not uri or uri.lower() == "dummy":
        log.warning("MODEL_URI vide : DummyPredictor utilise")
        return DummyPredictor()
    try:
        stable = _load(uri)
        canary_uri = os.getenv("CANARY_URI", "").strip()
        percent = float(os.getenv("CANARY_PERCENT", "0"))
        if canary_uri and percent > 0:
            log.info("Canary actif : %s a %s %%", canary_uri, percent)
            return CanaryPredictor(stable, _load(canary_uri), percent)
        return stable
    except Exception:
        log.exception("Echec du chargement de %s", uri)
        if os.getenv("MODEL_FALLBACK_DUMMY", "false").lower() == "true":
            return DummyPredictor()
        raise