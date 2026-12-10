"""Chargement unique du modele (P3). Independant de l'algorithme :
joblib.load (ou MLflow) puis predict_proba, comme demande par P2.

MODEL_URI :
  - vide                              -> DummyPredictor (repli)
  - chemin vers un .joblib            -> modele local
  - models:/fraud-model@production    -> alias du Registry MLflow (recommande)
  - models:/fraud-model/1, runs:/<run_id>/model

Canary (optionnel) : CANARY_URI + CANARY_PERCENT (ex. 5) -> une part du trafic
est servie par le second modele ; model_version dit lequel a repondu.

Incertitude : bloc "conformal" de meta.json (qhat) -> bande de non-decision,
sinon regle provisoire 1 - |2p - 1| >= UNCERTAINTY_THRESHOLD, interval = [p, p].
"""
import json
import logging
import os
import random
from pathlib import Path

import pandas as pd

from .predictor import DummyPredictor
from .schemas import PredictRequest

log = logging.getLogger("model_loader")

DEFAULT_COLUMNS = [f"V{i}" for i in range(1, 29)] + ["Amount"]
UNCERTAINTY_THRESHOLD = float(os.getenv("UNCERTAINTY_THRESHOLD", "0.6"))


class SklearnPredictor:
    """Enveloppe un Pipeline sklearn / XGBoost (ou tout objet avec predict_proba)."""

    def __init__(self, model, version: str, columns: list[str], conformal: dict | None = None):
        self.model = model
        self.version = version
        self.columns = columns
        self.conformal = conformal

    def predict(self, req: PredictRequest) -> dict:
        feats = req.features.model_dump()
        df = pd.DataFrame([[feats[c] for c in self.columns]], columns=self.columns)
        p = float(self.model.predict_proba(df)[:, 1][0])  # non arrondi

        uncertainty = 1 - abs(2 * p - 1)
        if self.conformal:
            qhat = float(self.conformal["qhat"])
            lo, hi = min(qhat, 1 - qhat), max(qhat, 1 - qhat)
            is_uncertain = lo <= p <= hi
            interval = [lo, hi]
        else:
            is_uncertain = uncertainty >= UNCERTAINTY_THRESHOLD
            interval = [p, p]
        return {
            "prediction": int(p >= 0.5),
            "probability": p,
            "uncertainty_score": uncertainty,
            "is_uncertain": is_uncertain,
            "interval": interval,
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


def _read_meta(folder: Path) -> dict:
    meta_file = folder / "meta.json"
    if meta_file.exists():
        return json.loads(meta_file.read_text(encoding="utf-8"))
    return {}


def _load_local(path: Path) -> SklearnPredictor:
    import joblib

    model = joblib.load(path)
    meta = _read_meta(path.parent)
    columns = meta.get("input_columns", DEFAULT_COLUMNS)
    version = meta.get("model_version", path.stem)
    return SklearnPredictor(model, version, columns, conformal=meta.get("conformal"))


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


def _download_meta(run_id: str | None) -> dict:
    if not run_id:
        return {}
    try:
        import mlflow.artifacts

        path = mlflow.artifacts.download_artifacts(run_id=run_id, artifact_path="meta.json")
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        log.warning("meta.json introuvable dans le run %s (colonnes par defaut)", run_id)
        return {}


def _load_mlflow(uri: str) -> SklearnPredictor:
    import mlflow
    import mlflow.sklearn

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    version, run_id = _resolve_mlflow(uri)
    meta = _download_meta(run_id)
    model = mlflow.sklearn.load_model(uri)
    return SklearnPredictor(
        model, version, meta.get("input_columns", DEFAULT_COLUMNS), conformal=meta.get("conformal")
    )


def _load(uri: str):
    if uri.startswith(("models:/", "runs:/")):
        return _load_mlflow(uri)
    return _load_local(Path(uri))


def load_predictor():
    uri = os.getenv("MODEL_URI", "").strip()
    if not uri:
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