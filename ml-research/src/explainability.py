"""Explicabilité du modèle champion (P2.9) : valeurs SHAP exactes, importance globale, explications locales.

S'appuie sur :
- P2.7 (artifacts/champion) : le pipeline champion et ses paramètres de calibration ;
- P2.6 : le bloc d'incertitude (pour savoir quelles transactions partent en revue) ;
- les contrats docs/contracts/human-review-contract.json (`shap_factors`) et risk-score-contract.json (`factors`) ;
- l'ADR-003 : le modèle est entraîné sur V1..V28 (composantes PCA anonymisées) + Amount : les libellés sont génériques.

Méthode : TreeSHAP EXACT, calculé par XGBoost lui-même (`pred_contribs=True`) : aucune dépendance supplémentaire,
et utilisable à l'identique par le serving (qui a déjà xgboost). La bibliothèque `shap` n'est utilisée qu'en contrôle croisé.

ATTENTION à l'interprétation : SHAP décrit comment le MODÈLE arrive à son score, pas la cause d'une fraude.
Les variables V1..V28 n'ont pas de sens métier.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import average_precision_score

from src.data_prep import SEED

NEUTRAL_EPS = 0.05          # |contribution| < 0,05 (log-odds) : « neutre »
TOP_K = 7                   # nombre de facteurs affichés (la maquette 3 en montre 7)


# ----------------------------------------------------------------------------------------------
# Lien entre variables transformées et colonnes d'entrée
# ----------------------------------------------------------------------------------------------
def transformed_to_input(pipe, columns, X_check=None):
    """Colonne d'ENTRÉE correspondant à chaque variable transformée (ordre du ColumnTransformer).
    Les noms de sortie ne sont pas disponibles (FunctionTransformer) : on lit donc l'ordre des transformateurs,
    puis on le VÉRIFIE en perturbant chaque colonne d'entrée et en regardant quelle variable transformée bouge."""
    ct = pipe[0]
    order = []
    for name, trans, cols in ct.transformers_:
        if name == "remainder" and isinstance(trans, str) and trans == "drop":
            continue
        order += list(cols)
    assert sorted(order) == sorted(columns), "Le prétraitement n'utilise pas exactement les colonnes attendues"
    if X_check is not None:                                   # vérification numérique
        base = pipe[:-1].transform(X_check[columns].iloc[:5])
        for col in columns:
            pert = X_check[columns].iloc[:5].copy()
            pert[col] = pert[col] + 1.0
            moved = np.flatnonzero(np.abs(np.asarray(pipe[:-1].transform(pert)) - np.asarray(base)).max(axis=0) > 1e-9)
            assert list(moved) == [order.index(col)], f"Correspondance incohérente pour {col}"
    return order


def booster_of(pipe):
    return pipe[-1].get_booster()


# ----------------------------------------------------------------------------------------------
# SHAP exact
# ----------------------------------------------------------------------------------------------
def shap_values(pipe, X, columns, order):
    """Retourne (phi, bias, margin) : phi (n, p) en ORDRE DES COLONNES D'ENTRÉE, contributions au log-odds du modèle
    brut ; bias = valeur de base (log-odds moyen) ; margin = log-odds brut prédit. margin = phi.sum(1) + bias."""
    import xgboost as xgb
    Z = np.asarray(pipe[:-1].transform(X[columns]), dtype=np.float32)
    b = booster_of(pipe)
    dm = xgb.DMatrix(Z, feature_names=b.feature_names)
    contribs = b.predict(dm, pred_contribs=True)
    margin = b.predict(dm, output_margin=True)
    idx = [order.index(c) for c in columns]                   # réordonne : colonne d'entrée -> variable transformée
    return contribs[:, idx].astype(float), float(contribs[0, -1]), margin.astype(float)


def calibration_scale(cal_params):
    """Platt agit en logit : logit_calibré = coef * logit_brut + intercept. Les contributions, exprimées dans l'échelle
    calibrée, sont donc phi * coef. Pour un calibrateur non linéaire (isotonique) on garde l'échelle brute."""
    if cal_params["method"] == "platt":
        return float(cal_params["coef"]), float(cal_params["intercept"]), True
    return 1.0, 0.0, cal_params["method"] == "none"


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.asarray(z, float)))


# ----------------------------------------------------------------------------------------------
# Importance globale
# ----------------------------------------------------------------------------------------------
def global_importance(phi, columns, y, label):
    """Importance moyenne |SHAP| (échelle brute), globalement et par groupe."""
    absphi = np.abs(phi)
    y, label = np.asarray(y), np.asarray(label)
    tab = pd.DataFrame({"mean_abs_shap": absphi.mean(0)}, index=columns)
    tab["part_%"] = 100 * tab["mean_abs_shap"] / tab["mean_abs_shap"].sum()
    tab["fraudes_reelles"] = absphi[y == 1].mean(0)
    tab["incertaines_revue"] = absphi[label == "uncertain"].mean(0)
    tab["legitimes_approuvees"] = absphi[label == "legitimate"].mean(0)
    return tab.sort_values("mean_abs_shap", ascending=False)


def gain_importance(pipe, columns, order):
    b = booster_of(pipe)
    score = b.get_score(importance_type="gain")
    names = b.feature_names or [f"f{i}" for i in range(len(order))]
    out = pd.Series(0.0, index=columns)
    for i, n in enumerate(names):
        out[order[i]] = score.get(n, 0.0)
    return out


def permutation_importance(pipe, X, y, columns, n_repeats=3, seed=SEED):
    """Baisse de PR-AUC quand on mélange une colonne d'entrée (moyenne sur n_repeats)."""
    y = np.asarray(y)
    rng = np.random.default_rng(seed)
    base = average_precision_score(y, pipe.predict_proba(X[columns])[:, 1])
    out = {}
    for c in columns:
        drops = []
        for _ in range(n_repeats):
            Xp = X[columns].copy()
            Xp[c] = rng.permutation(Xp[c].to_numpy())
            drops.append(base - average_precision_score(y, pipe.predict_proba(Xp)[:, 1]))
        out[c] = float(np.mean(drops))
    return pd.Series(out), float(base)


def rank_agreement(a, b):
    """Corrélation de rangs de Spearman et recouvrement du top 5 entre deux importances (Series de même index)."""
    rho = float(stats.spearmanr(a.loc[b.index], b).statistic)
    top = lambda s: set(s.sort_values(ascending=False).index[:5])
    return rho, len(top(a) & top(b))


# ----------------------------------------------------------------------------------------------
# Explications locales (formats des contrats)
# ----------------------------------------------------------------------------------------------
def fmt_value(col, v):
    return f"{col} = {v:.2f}" if col == "Amount" else f"{col} = {v:.3f}"


def local_factors(phi_row, x_row, columns, scale, top_k=TOP_K, eps=NEUTRAL_EPS):
    """Facteurs d'UNE transaction, dans l'échelle des log-odds CALIBRÉS (contribution = scale * phi).
    Retourne (shap_factors au format human-review-contract, factors au format risk-score-contract, somme des autres)."""
    c = scale * np.asarray(phi_row, float)
    order = np.argsort(-np.abs(c))
    top = order[:top_k]
    shap_factors = [{"feature": fmt_value(columns[i], float(x_row[i])), "contribution": round(float(c[i]), 4),
                     "type": "fraud_risk" if c[i] > eps else ("safe" if c[i] < -eps else "neutral")} for i in top]
    factors = [{"f": columns[i], "c": round(float(c[i]), 4)} for i in top]
    others = round(float(c[order[top_k:]].sum()), 4)
    return shap_factors, factors, others


def concentration(phi, scale=1.0):
    """Combien de variables faut-il pour expliquer 80 % de la contribution absolue d'une transaction ?"""
    a = np.sort(np.abs(scale * phi), axis=1)[:, ::-1]
    cum = np.cumsum(a, axis=1) / np.maximum(a.sum(axis=1, keepdims=True), 1e-12)
    return (cum < 0.8).sum(axis=1) + 1


# ----------------------------------------------------------------------------------------------
# Figures
# ----------------------------------------------------------------------------------------------
def plot_global_bar(tab, ax, top=15):
    t = tab.head(top).iloc[::-1]
    ax.barh(t.index, t["mean_abs_shap"], color="#4c72b0")
    ax.set_xlabel("importance moyenne |SHAP| (log-odds du modèle brut)")
    ax.set_title(f"Importance globale des variables (top {top})")
    return ax


def plot_beeswarm(phi, X, columns, tab, ax, top=10, seed=SEED):
    """Nuage SHAP : une ligne par variable, un point par transaction ; couleur = valeur de la variable (bas -> haut)."""
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(phi), min(3000, len(phi)), replace=False)
    names = list(tab.index[:top])[::-1]
    for r, n in enumerate(names):
        j = columns.index(n)
        v = X[n].to_numpy()[idx]
        rk = stats.rankdata(v) / len(v)
        ax.scatter(phi[idx, j], r + rng.uniform(-0.3, 0.3, len(idx)), c=rk, cmap="coolwarm", s=4, alpha=0.6)
    ax.set_yticks(range(len(names)), names), ax.axvline(0, color="gray", lw=0.8)
    ax.set_xlabel("contribution SHAP (log-odds) : à droite = pousse vers « fraude »")
    ax.set_title("Effet de chaque variable (couleur : valeur basse en bleu, haute en rouge)")
    return ax


def plot_waterfall(base_cal, c, x_row, columns, ax, title, top_k=8):
    """Cascade des contributions d'une transaction, de la valeur de base au score (log-odds calibrés)."""
    order = np.argsort(-np.abs(c))
    top = order[:top_k]
    rest = float(c[order[top_k:]].sum())
    labels = [fmt_value(columns[i], float(x_row[i])) for i in top] + [f"autres ({len(c) - top_k})"]
    vals = [float(c[i]) for i in top] + [rest]
    start, ypos = base_cal, np.arange(len(vals))[::-1]
    for y_, v in zip(ypos, vals):
        ax.barh(y_, v, left=start, color="#d62728" if v > 0 else "#2ca02c")
        start += v
    ax.set_yticks(ypos, labels)
    ax.axvline(base_cal, color="gray", ls="--", lw=1, label="valeur de base")
    ax.axvline(start, color="black", lw=1.4, label="score final")
    ax.margins(x=0.12)
    ax.legend(loc="best", fontsize=8, framealpha=0.9)
    ax.set_xlabel("log-odds calibrés")
    ax.set_title(title, fontsize=10)
    return ax


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
