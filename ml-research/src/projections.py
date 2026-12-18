"""Projections en 2D / 3D pour l'écran ML Analytics (P2.8, tâche T7 : partie données).

S'appuie sur :
- P2.7 (artifacts/champion) : le pipeline champion (son prétraitement définit l'espace de projection) et le bloc
  d'incertitude (pour colorer les points comme le fera le service) ;
- P2.2 (data_prep) : mêmes lots, même graine ;
- le contrat docs/contracts/openapi-spec.yaml (GET /api/v1/analytics/umap : total_points, points[x, y, label, tx_id]).

Rappel de principe : ces méthodes sont NON SUPERVISÉES (elles ne voient jamais les étiquettes). Elles servent à
VISUALISER, jamais à décider. Les distances et la taille des amas de t-SNE / UMAP ne sont pas interprétables.

Dépendances : numpy, pandas, scikit-learn, matplotlib (déjà installées) ; umap-learn (pip install umap-learn).
"""
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE, trustworthiness
from sklearn.neighbors import NearestNeighbors

from src import uncertainty_serving_reference as ref
from src.data_prep import SEED

LABELS = ["legitimate", "fraud", "uncertain"]          # valeurs autorisées par le contrat OpenAPI


# ----------------------------------------------------------------------------------------------
# Échantillon
# ----------------------------------------------------------------------------------------------
def model_view(pipe, X, columns, params):
    """Ce que verrait le service pour chaque transaction : probabilité brute, décision, incertitude, étiquette de carte."""
    p_raw = pipe.predict_proba(X[columns])[:, 1]
    out = [ref.apply(float(p), params) for p in p_raw]
    dec = np.array([o["decision"] for o in out])
    unc = np.array([o["is_uncertain"] for o in out])
    label = np.where(unc | (dec == "HUMAN_REVIEW"), "uncertain", np.where(dec == "BLOCKED", "fraud", "legitimate"))
    return pd.DataFrame({"p_raw": p_raw, "p": [o["probability"] for o in out], "u": [o["uncertainty_score"] for o in out],
                         "is_uncertain": unc, "decision": dec, "label": label}, index=X.index)


def stratified_sample(view, y, n=8000, seed=SEED):
    """n transactions contenant TOUTES les fraudes et TOUS les cas envoyés en revue, complétées par des légitimes tirées
    au hasard. L'échantillon est donc enrichi en cas rares : il ne reflète pas les proportions réelles."""
    y = np.asarray(y)
    must = np.flatnonzero((y == 1) | (view["label"].to_numpy() == "uncertain"))
    if len(must) > n:
        raise ValueError(f"{len(must)} cas rares > n={n}")
    rng = np.random.default_rng(seed)
    rest = np.flatnonzero(~np.isin(np.arange(len(y)), must))
    idx = np.concatenate([must, rng.choice(rest, n - len(must), replace=False)])
    rng.shuffle(idx)                                    # aucun ordre exploitable
    return idx


# ----------------------------------------------------------------------------------------------
# Méthodes
# ----------------------------------------------------------------------------------------------
def fit_pca(Z, n_components, seed=SEED):
    m = PCA(n_components=n_components, random_state=seed)
    return m.fit_transform(Z), {"explained_variance_ratio": m.explained_variance_ratio_.tolist(),
                                "explained_variance_cumulative": float(m.explained_variance_ratio_.sum())}


def fit_tsne(Z, n_components, perplexity=30, seed=SEED):
    m = TSNE(n_components=n_components, perplexity=perplexity, init="pca", learning_rate="auto", max_iter=1000,
             random_state=seed, n_jobs=-1)
    E = m.fit_transform(Z)
    return E, {"perplexity": perplexity, "kl_divergence": float(m.kl_divergence_), "n_iter": int(m.n_iter_)}


def fit_umap(Z, n_components, n_neighbors=15, min_dist=0.1, seed=SEED):
    import umap
    m = umap.UMAP(n_components=n_components, n_neighbors=n_neighbors, min_dist=min_dist, metric="euclidean",
                  random_state=seed, n_jobs=1)           # random_state fixé => reproductible (calcul mono-cœur)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)       # avertissement de dépréciation interne à umap-learn
        E = m.fit_transform(Z)
    return E, {"n_neighbors": n_neighbors, "min_dist": min_dist}


# ----------------------------------------------------------------------------------------------
# Qualité des projections
# ----------------------------------------------------------------------------------------------
def trustworthiness_subset(Z, E, n_sub=2000, k=10, seed=SEED):
    """Confiance (0 à 1) : les voisins que la carte rapproche le sont-ils aussi dans l'espace d'origine ?
    Calculée sur un sous-échantillon (le calcul exact est quadratique)."""
    idx = np.random.default_rng(seed).choice(len(Z), min(n_sub, len(Z)), replace=False)
    return float(trustworthiness(Z[idx], E[idx], n_neighbors=k))


def neighbour_fraud_share(E, is_fraud, k=15):
    """Pour chaque point : part de VRAIES fraudes parmi ses k plus proches voisins (soi-même exclu)."""
    nn = NearestNeighbors(n_neighbors=k + 1).fit(E)
    idx = nn.kneighbors(E, return_distance=False)[:, 1:]
    return np.asarray(is_fraud, float)[idx].mean(axis=1)


def group_table(shares_by_space, label):
    """Part moyenne de fraudes dans le voisinage, par groupe de points et par espace (origine / cartes)."""
    label = np.asarray(label)
    rows = {}
    for g, name in [("legitimate", "légitimes approuvées"), ("uncertain", "incertaines (revue)"), ("fraud", "fraudes bloquées")]:
        rows[name] = {space: float(np.mean(s[label == g])) if (label == g).any() else np.nan for space, s in shares_by_space.items()}
    return pd.DataFrame(rows).T


# ----------------------------------------------------------------------------------------------
# Export
# ----------------------------------------------------------------------------------------------
def _num(x, nd=4):
    return round(float(x), nd)


def export_projection(path, method, E, tx_ids, view_s, y_s, info, space_note, sampling):
    dims = E.shape[1]
    pts = []
    for i in range(len(E)):
        d = {"tx_id": tx_ids[i], "x": _num(E[i, 0]), "y": _num(E[i, 1])}
        if dims == 3:
            d["z"] = _num(E[i, 2])
        d.update({"label": view_s["label"].iloc[i], "true_class": int(y_s[i]),
                  "p": float(f"{view_s['p'].iloc[i]:.6g}"), "u": round(float(view_s["u"].iloc[i]), 3)})
        pts.append(d)
    payload = {"method": method, "dimensions": dims, "total_points": len(pts), "space": space_note,
               "sampling": sampling, "parameters": info, "points": pts}
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return Path(path).stat().st_size
