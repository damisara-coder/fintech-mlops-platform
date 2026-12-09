"""P3.2 : enregistre la validation statistique de P2 (P2.5) dans MLflow.
Un run par modele (50 splits = 10 folds x 5 graines) + un run de synthese
(tests de Wilcoxon corriges par Holm, figures, JSON)."""
import json
import os
from pathlib import Path

import mlflow
import pandas as pd

TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000")
EXPERIMENT = "fraud-benchmark"
SV = Path(__file__).resolve().parents[2] / "ml-research" / "artifacts" / "stat_validation"
SV_JSON = SV.parent / "stat_validation.json"

LABELS = {"gb": "XGBoost", "rf": "Random Forest", "mlp": "MLP",
          "svm": "SVM (RBF)", "logreg": "Regression logistique"}
METRICS = ["pr_auc", "roc_auc", "f1", "mcc", "brier", "fit_time_s"]

scores = pd.read_csv(SV / "cv_scores_long.csv")
desc = pd.read_csv(SV / "descriptive_pr_auc.csv").set_index("model")
pairs = pd.read_csv(SV / "pairwise_pr_auc.csv")
info = json.loads(SV_JSON.read_text(encoding="utf-8"))

mlflow.set_tracking_uri(TRACKING_URI)
mlflow.set_experiment(EXPERIMENT)

# 1) un run par modele
for key, label in LABELS.items():
    sub = scores[scores["model"] == key].sort_values("split")
    if sub.empty:
        print("Modele absent :", key)
        continue
    with mlflow.start_run(run_name=f"stat-{key}"):
        mlflow.set_tags({"source": "P2.5", "algo_label": label})
        mlflow.log_params({"algorithm": key, "n_splits": len(sub),
                           "protocol": "10 folds x 5 seeds", "primary_metric": "pr_auc"})
        for m in METRICS:
            mlflow.log_metric(f"{m}_mean", float(sub[m].mean()))
            mlflow.log_metric(f"{m}_std", float(sub[m].std()))
        mlflow.log_metric("pr_auc_mean_rank", float(desc.loc[key, "mean_rank"]))
        mlflow.log_metric("pr_auc_wins", float(desc.loc[key, "wins"]))
        for _, r in sub.iterrows():
            mlflow.log_metric("pr_auc", float(r["pr_auc"]), step=int(r["split"]))
        print("OK", key, "PR-AUC moyen", round(float(sub["pr_auc"].mean()), 4))

# 2) run de synthese : tests par paires (Wilcoxon + Holm)
with mlflow.start_run(run_name="stat-validation-summary"):
    mlflow.set_tags({"source": "P2.5", "kind": "summary"})
    mlflow.log_params({"alpha": str(info.get("alpha")),
                       "posthoc": str(info.get("posthoc"))[:250],
                       "correction": str(info.get("correction"))[:250],
                       "champion": json.dumps(info.get("champion"), ensure_ascii=False)[:250]})
    for _, r in pairs.iterrows():
        tag = f"{r['A']}_vs_{r['B']}"
        mlflow.log_metric(f"mean_diff_{tag}", float(r["mean_diff"]))
        mlflow.log_metric(f"p_holm_{tag}", float(r["p_holm"]))
        mlflow.log_metric(f"cohen_dz_{tag}", float(r["cohen_dz"]))
        mlflow.log_metric(f"significant_{tag}", 1.0 if bool(r["significant"]) else 0.0)
    for f in SV.glob("*"):
        if f.suffix in (".csv", ".png"):
            mlflow.log_artifact(str(f), artifact_path="stat_validation")
    mlflow.log_artifact(str(SV_JSON))
    print("OK synthese :", len(pairs), "comparaisons par paires")