"""P3.2 / P3.5 : enregistre le modele champion de P2 (P2.7) dans MLflow.
Cree une version de 'fraud-model' et pose l'alias 'production' dessus.
meta.json, uncertainty.json et explain_params.json sont ranges a la racine du run :
model_loader et /explain les y retrouvent quand le modele est servi depuis le Registry."""
import json
import os
from pathlib import Path

import joblib
import mlflow
import mlflow.sklearn
import pandas as pd
from mlflow import MlflowClient

TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000")
EXPERIMENT = "fraud-champion"
REGISTERED_NAME = os.getenv("REGISTERED_MODEL_NAME", "fraud-model")
ROOT = Path(__file__).resolve().parents[2]
PKG = Path(os.getenv("CHAMPION_DIR", ROOT / "ml-research" / "artifacts" / "champion"))
EXPLAIN_PARAMS = Path(os.getenv("EXPLAIN_PARAMS", ROOT / "ml-research" / "artifacts" / "explainability" / "explain_params.json"))


def flatten(prefix, obj, out):
    """Aplatit un dict en metriques numeriques (ignore les valeurs non numeriques)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            flatten(f"{prefix}_{k}" if prefix else str(k), v, out)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out[prefix.replace(".", "_").replace(" ", "_")] = float(obj)


meta = json.loads((PKG / "meta.json").read_text(encoding="utf-8"))
model = joblib.load(PKG / "model.joblib")
cols = meta["input_columns"]

mlflow.set_tracking_uri(TRACKING_URI)
mlflow.set_experiment(EXPERIMENT)

with mlflow.start_run(run_name=meta["model_version"]) as run:
    mlflow.set_tags({"status": "champion", "source": "P2.7"})
    mlflow.log_params({
        "model_version": meta["model_version"],
        "model_type": str(meta.get("model_type"))[:250],
        "n_features": len(cols),
    })
    metrics = {}
    flatten("test", meta.get("metrics_on_test_set", {}), metrics)
    flatten("calib", meta.get("metrics_on_calibration_set", {}), metrics)
    flatten("latency", meta.get("latency_with_uncertainty", {}), metrics)
    for k, v in metrics.items():
        mlflow.log_metric(k[:240], v)
    example = pd.DataFrame([[0.0] * len(cols)], columns=cols)
    mlflow.sklearn.log_model(model, artifact_path="model", input_example=example,
                             registered_model_name=REGISTERED_NAME)
    # fichiers lus par model_loader et par /explain, a la racine du run
    for name in ("meta.json", "uncertainty.json", "feature_schema.json", "MANIFEST.json"):
        mlflow.log_artifact(str(PKG / name))
    if EXPLAIN_PARAMS.exists():
        mlflow.log_artifact(str(EXPLAIN_PARAMS))
    else:
        print("ATTENTION : explain_params.json introuvable, /explain sera indisponible depuis le Registry :", EXPLAIN_PARAMS)
    run_id = run.info.run_id
    print("Run :", run_id, "-", len(metrics), "metriques")

client = MlflowClient()
versions = [v for v in client.search_model_versions(f"name='{REGISTERED_NAME}'") if v.run_id == run_id]
version = str(max(int(v.version) for v in versions))
client.set_registered_model_alias(REGISTERED_NAME, "production", version)
print(f"{REGISTERED_NAME}: alias 'production' -> v{version}")