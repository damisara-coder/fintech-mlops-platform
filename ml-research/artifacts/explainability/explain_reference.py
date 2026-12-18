"""Implémentation de RÉFÉRENCE de l'explication locale pour le service FastAPI (P3).

À copier dans mlops-serving/app/explain.py. Dépendances : numpy, pandas, xgboost (déjà requis par le modèle).
Entrées : le pipeline champion déjà chargé (joblib), les 29 features de la transaction, et `explain_params.json`.

    from app.explain import explain
    out = explain(pipeline, features, explain_params)      # explain_params = json.load(open("explain_params.json"))

Sortie : shap_factors (format human-review-contract), factors (format risk-score-contract), others_sum, base_value.
Les contributions sont en LOG-ODDS CALIBRÉS : base_value + somme(contributions) + others_sum = logit de la probabilité
renvoyée par /predict. À n'appeler que pour les transactions en revue humaine (≈ 1 ms de plus), pas à chaque requête.

ATTENTION : SHAP décrit le comportement du modèle, pas la cause d'une fraude. V1..V28 sont anonymisées (ADR-003).
"""
import numpy as np
import pandas as pd
import xgboost as xgb


def _fmt(col, v):
    return f"{col} = {v:.2f}" if col == "Amount" else f"{col} = {v:.3f}"


def explain(pipe, features, params, top_k=None):
    cols = params["input_columns"]
    top_k = top_k or params["top_k"]
    eps = params["neutral_eps"]
    x = [float(features[c]) for c in cols]
    X = pd.DataFrame([x], columns=cols)
    Z = np.asarray(pipe[:-1].transform(X), dtype=np.float32)
    booster = pipe[-1].get_booster()
    contribs = booster.predict(xgb.DMatrix(Z, feature_names=booster.feature_names), pred_contribs=True)[0]
    order = params["transformed_to_input"]                       # variable transformée i -> colonne d'entrée
    phi = {order[i]: float(contribs[i]) for i in range(len(order))}
    scale = params["calibration_scale"]
    c = [scale * phi[col] for col in cols]
    idx = sorted(range(len(cols)), key=lambda i: -abs(c[i]))
    top = idx[:top_k]
    return {
        "shap_factors": [{"feature": _fmt(cols[i], x[i]), "contribution": round(c[i], 4),
                          "type": "fraud_risk" if c[i] > eps else ("safe" if c[i] < -eps else "neutral")} for i in top],
        "factors": [{"f": cols[i], "c": round(c[i], 4)} for i in top],
        "others_sum": round(sum(c[i] for i in idx[top_k:]), 4),
        "base_value": params["base_value_calibrated"],
    }
