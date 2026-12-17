"""Packaging du modèle champion pour le serving (P2.7).

S'appuie sur :
- P2.5 (stat_validation.json)  : le champion et la preuve statistique ;
- P2.6 (artifacts/uncertainty) : le modèle entraîné, les seuils d'incertitude, les cas de test ;
- le format du package provisoire de P2.3 (meta.json, feature_schema.json) que le model_loader de P3 lit déjà.

Dépendances : numpy, pandas, scikit-learn, joblib (déjà installées).
"""
import hashlib
import json
import platform
import shutil
import time
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, brier_score_loss, f1_score, matthews_corrcoef,
                             precision_score, recall_score, roc_auc_score)

from src import uncertainty_serving_reference as ref
from src.data_prep import SEED

SERVING_LIBS = ["scikit-learn", "xgboost", "numpy", "pandas", "scipy", "joblib"]
ALLOWED_MODULE_PREFIXES = ("sklearn", "xgboost", "numpy", "pandas", "scipy", "builtins", "joblib", "imblearn")


# ----------------------------------------------------------------------------------------------
# Utilitaires
# ----------------------------------------------------------------------------------------------
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def package_versions():
    out = {"python": platform.python_version()}
    for lib in SERVING_LIBS:
        try:
            out[lib] = metadata.version(lib)
        except metadata.PackageNotFoundError:
            out[lib] = None
    return out


def custom_dependencies(obj, _seen=None):
    """Modules des classes et fonctions contenues dans le pipeline. Si l'un d'eux n'est pas une bibliothèque
    standard du serving (ex. `src.data_prep`), P3 ne pourra PAS charger le modèle sans notre code source."""
    _seen = _seen if _seen is not None else set()
    mods = set()
    if id(obj) in _seen:
        return mods
    _seen.add(id(obj))
    mods.add(type(obj).__module__)
    if hasattr(obj, "func") and callable(getattr(obj, "func")):          # FunctionTransformer
        mods.add(getattr(obj.func, "__module__", "") or "")
    children = []
    for attr in ("steps", "transformers", "transformers_"):
        for item in getattr(obj, attr, []) or []:
            children += [x for x in item if hasattr(x, "fit") or hasattr(x, "steps") or hasattr(x, "transformers")]
    for c in children:
        mods |= custom_dependencies(c, _seen)
    return {m for m in mods if m}


def foreign_modules(mods):
    return sorted(m for m in mods if not m.startswith(ALLOWED_MODULE_PREFIXES) and m not in ("numpy",))


# ----------------------------------------------------------------------------------------------
# Rapport de performance
# ----------------------------------------------------------------------------------------------
def point_metrics(y, p, thr=0.5):
    pred = (p >= thr).astype(int)
    return {"pr_auc": average_precision_score(y, p), "roc_auc": roc_auc_score(y, p), "f1": f1_score(y, pred, zero_division=0),
            "mcc": matthews_corrcoef(y, pred), "precision": precision_score(y, pred, zero_division=0),
            "recall": recall_score(y, pred), "brier": brier_score_loss(y, p)}


def metrics_with_ci(y, p, thr=0.5, n_boot=500, seed=SEED, level=0.95):
    """Métriques au seuil 0,5 avec IC bootstrap stratifié (on rééchantillonne séparément fraudes et légitimes)."""
    y, p = np.asarray(y), np.asarray(p, float)
    rng = np.random.default_rng(seed)
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    boots = []
    for _ in range(n_boot):
        idx = np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))])
        boots.append(point_metrics(y[idx], p[idx], thr))
    boots = pd.DataFrame(boots)
    a = (1 - level) / 2 * 100
    pt = point_metrics(y, p, thr)
    return {k: {"value": float(pt[k]), "ci_low": float(np.percentile(boots[k], a)), "ci_high": float(np.percentile(boots[k], 100 - a))} for k in pt}


def confusion(y, p, thr=0.5):
    y, pred = np.asarray(y), (np.asarray(p) >= thr).astype(int)
    return {"tn": int(((pred == 0) & (y == 0)).sum()), "fp": int(((pred == 1) & (y == 0)).sum()),
            "fn": int(((pred == 0) & (y == 1)).sum()), "tp": int(((pred == 1) & (y == 1)).sum())}


def single_row_latency(pipe, X_sample, columns, params, n=300, seed=SEED):
    """Latence d'UNE prédiction (DataFrame d'une ligne), comme le fera le service : modèle seul, puis modèle + incertitude."""
    rng = np.random.default_rng(seed)
    rows = X_sample.iloc[rng.choice(len(X_sample), n, replace=False)]
    for i in range(10):                                                  # échauffement
        pipe.predict_proba(rows.iloc[[i]][columns])
    t_model, t_total = [], []
    for i in range(n):
        row = rows.iloc[[i]][columns]
        t0 = time.perf_counter()
        p = float(pipe.predict_proba(row)[:, 1][0])
        t1 = time.perf_counter()
        ref.apply(p, params)
        t2 = time.perf_counter()
        t_model.append((t1 - t0) * 1000), t_total.append((t2 - t0) * 1000)
    q = lambda a: {"median_ms": round(float(np.median(a)), 2), "p95_ms": round(float(np.percentile(a, 95)), 2)}
    return {"model_only": q(t_model), "model_plus_uncertainty": q(t_total)}


# ----------------------------------------------------------------------------------------------
# Transactions de démonstration et échantillon de vérification
# ----------------------------------------------------------------------------------------------
def _features(X, i, columns):
    return {c: float(X.iloc[i][c]) for c in columns}


def pick_demo_transactions(X, y, p_raw, params, columns):
    """Trois transactions RÉELLES du lot de test, une par scénario du simulateur (maquette 6) :
    normale approuvée, fraude bloquée, cas incertain (le plus ambigu)."""
    y = np.asarray(y)
    out = [ref.apply(float(p), params) for p in p_raw]
    dec = np.array([o["decision"] for o in out])
    unc = np.array([o["uncertainty_score"] for o in out])
    amount = X["Amount"].to_numpy()
    legit_ok = np.flatnonzero((y == 0) & (dec == "APPROVED"))
    med = np.median(amount[legit_ok])
    i_norm = legit_ok[np.argmin(np.abs(amount[legit_ok] - med))]            # légitime « typique »
    fraud_blk = np.flatnonzero((y == 1) & (dec == "BLOCKED"))
    i_fraud = fraud_blk[np.argsort(np.asarray(p_raw)[fraud_blk])[len(fraud_blk) // 2]]   # fraude bloquée, score médian
    i_unc = int(np.argmax(np.where(np.array([o["is_uncertain"] for o in out]), unc, -1)))   # incertain le plus ambigu
    demos = []
    for scen, i in [("normal", i_norm), ("fraude", i_fraud), ("incertain", i_unc)]:
        demos.append({"scenario": scen, "test_row_index": int(i), "true_label": int(y[i]),
                      "features": _features(X, i, columns), "expected_p_raw": float(p_raw[i]), "expected": out[i]})
    return demos


def make_verification_sample(X, y, p_raw, params, columns, n_legit=170, n_fraud=30, seed=SEED):
    """Échantillon de transactions du lot de test avec les sorties attendues : permet à P3 de vérifier le
    modèle dans SON environnement. On force l'inclusion de transactions incertaines et bloquées."""
    y, p_raw = np.asarray(y), np.asarray(p_raw)
    rng = np.random.default_rng(seed)
    idx = list(rng.choice(np.flatnonzero(y == 0), n_legit, replace=False)) + list(rng.choice(np.flatnonzero(y == 1), n_fraud, replace=False))
    unc = [i for i in range(len(p_raw)) if ref.apply(float(p_raw[i]), params)["is_uncertain"]]
    idx = sorted(set(idx) | set(unc[:40]))
    return [{"test_row_index": int(i), "true_label": int(y[i]), "features": _features(X, i, columns),
             "expected_p_raw": float(p_raw[i]), "expected": ref.apply(float(p_raw[i]), params)} for i in idx]


# ----------------------------------------------------------------------------------------------
# Construction du dossier
# ----------------------------------------------------------------------------------------------
def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=float), encoding="utf-8")


def build_manifest(folder, exclude=("MANIFEST.json",)):
    files = {}
    for f in sorted(Path(folder).iterdir()):
        if f.is_file() and f.name not in exclude:
            files[f.name] = {"sha256": sha256_file(f), "bytes": f.stat().st_size}
    return {"schema_version": "1.0.0", "files": files}


def requirements_text(versions):
    lines = ["# Versions avec lesquelles le modèle a été produit ET vérifié (P2.7).",
             "# Le serving doit installer EXACTEMENT celles-ci pour lire model.joblib.",
             "# Contrôle : python verify_package.py"]
    lines += [f"{lib}=={versions[lib]}" for lib in SERVING_LIBS if versions.get(lib)]
    return "\n".join(lines) + "\n"


def copy_into(folder, src, name=None):
    dst = Path(folder) / (name or Path(src).name)
    shutil.copyfile(src, dst)
    return dst
