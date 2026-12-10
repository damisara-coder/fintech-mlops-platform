"""P3.6 : gestion du Model Registry MLflow par alias.

  python scripts/registry.py demo                    cree 2 versions jouets (production = v-1, staging = derniere)
  python scripts/registry.py list --name fraud-model-demo    affiche versions et alias
  python scripts/registry.py alias --alias production --version 2    promotion ou retour arriere
"""
import argparse
import os

import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
from mlflow import MlflowClient
from sklearn.linear_model import LogisticRegression

TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000")
COLS = [f"V{i}" for i in range(1, 29)] + ["Amount"]
DEMO_NAME = "fraud-model-demo"

mlflow.set_tracking_uri(TRACKING_URI)
client = MlflowClient()


def cmd_demo(_):
    mlflow.set_experiment("fraud-champion")
    for seed in (1, 2):
        rng = np.random.default_rng(seed)
        X = pd.DataFrame(rng.normal(size=(300, 29)), columns=COLS)
        y = ((-X["V14"] + rng.normal(size=300)) > 0.5).astype(int)
        model = LogisticRegression(max_iter=500).fit(X, y)
        with mlflow.start_run(run_name=f"demo-seed{seed}"):
            mlflow.set_tag("status", "demo")
            mlflow.log_param("seed", seed)
            mlflow.log_dict({"model_version": f"demo-{seed}", "input_columns": COLS}, "meta.json")
            mlflow.sklearn.log_model(model, "model", input_example=X.head(1),
                                     registered_model_name=DEMO_NAME)
    versions = sorted(int(v.version) for v in client.search_model_versions(f"name='{DEMO_NAME}'"))
    prod, stag = versions[-2], versions[-1]
    # MLflow 2.16 exige une chaine pour la version
    client.set_registered_model_alias(DEMO_NAME, "production", str(prod))
    client.set_registered_model_alias(DEMO_NAME, "staging", str(stag))
    print(f"{DEMO_NAME}: production -> v{prod}, staging -> v{stag}")


def cmd_list(a):
    rm = client.get_registered_model(a.name)
    by_version = {}
    for alias, ver in rm.aliases.items():
        by_version.setdefault(str(ver), []).append(alias)
    for mv in sorted(client.search_model_versions(f"name='{a.name}'"), key=lambda m: int(m.version)):
        print(f"v{mv.version}  aliases={by_version.get(str(mv.version), [])}  run={mv.run_id[:8]}")


def cmd_alias(a):
    client.set_registered_model_alias(a.name, a.alias, str(a.version))
    print(f"{a.name}: alias '{a.alias}' -> v{a.version}")


p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="cmd", required=True)
sub.add_parser("demo").set_defaults(fn=cmd_demo)

lst = sub.add_parser("list")
lst.add_argument("--name", default=DEMO_NAME)
lst.set_defaults(fn=cmd_list)

al = sub.add_parser("alias")
al.add_argument("--name", default=DEMO_NAME)
al.add_argument("--alias", required=True)
al.add_argument("--version", required=True)
al.set_defaults(fn=cmd_alias)

args = p.parse_args()
args.fn(args)