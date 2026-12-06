"""Validation statistique des modèles (P2.5, tâche T3).

S'appuie sur le travail déjà fait :
- data_prep.py (P2.2)  : mêmes lots, même prétraitement, graine 42 ;
- benchmark.py (P2.4)  : mêmes modèles, mêmes réglages, mêmes métriques.

Ce module ajoute seulement ce qui manque :
1. une validation croisée 10 plis x 5 répétitions REPRENABLE (un plantage ne fait pas tout perdre) ;
2. les tests : Friedman, Wilcoxon signé apparié + correction de Holm, tailles d'effet, IC bootstrap ;
3. la règle de choix du champion, écrite avant de voir les résultats ;
4. les figures et l'export JSON pour P3 (MLflow) et P4 (écran ML Analytics).

Dépendances : numpy, pandas, scipy, scikit-learn, matplotlib, seaborn (déjà installées). Rien de nouveau.
"""
import json
import time
import warnings
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.model_selection import RepeatedStratifiedKFold

from src.benchmark import MODELS, _cache_tag, compute_metrics, make_pipeline
from src.data_prep import SEED

LOWER_IS_BETTER = {"brier"}          # pour tous les autres, plus haut = mieux
# Valeurs critiques q_alpha (alpha = 0,05) du test de Nemenyi (Demsar, 2006), pour k = 2..10 modèles
NEMENYI_Q05 = {2: 1.960, 3: 2.344, 4: 2.569, 5: 2.728, 6: 2.850, 7: 2.949, 8: 3.031, 9: 3.102, 10: 3.164}


# =============================================================================================
# 1. Validation croisée répétée, reprenable
# =============================================================================================
def cache_path(cache_dir, key, n_splits, n_repeats, **kw):
    """Même convention de nommage que benchmark.cross_validate_model."""
    return Path(cache_dir) / f"cv_{key}_{_cache_tag(key, kw)}_{n_splits}x{n_repeats}.csv"


def run_cv_resumable(key, X, y, n_splits=10, n_repeats=5, seed=SEED, cache_dir=None, **kw):
    """Comme benchmark.cross_validate_model, mais enregistre APRÈS CHAQUE PLI.
    Si le calcul s'interrompt (veille du PC, plantage), la relance reprend au pli suivant.
    Ajoute n_val / n_fraud_val, qui servent à PROUVER que tous les modèles ont vu les mêmes plis."""
    final = cache_path(cache_dir, key, n_splits, n_repeats, **kw)
    final.parent.mkdir(parents=True, exist_ok=True)
    if final.exists():
        print(f"  (résultats déjà calculés, chargés depuis {final.name})")
        return pd.read_csv(final)
    partial = final.with_suffix(".partial.csv")
    rows = pd.read_csv(partial).to_dict("records") if partial.exists() else []
    if rows:
        print(f"  reprise après {len(rows)} plis déjà faits")
    y_arr = np.asarray(y)
    cv = RepeatedStratifiedKFold(n_splits=n_splits, n_repeats=n_repeats, random_state=seed)
    total = n_splits * n_repeats
    for i, (tr, va) in enumerate(cv.split(X, y_arr)):
        if i < len(rows):
            continue
        pipe = make_pipeline(key, **kw)
        t0 = time.time()
        with warnings.catch_warnings():     # SVC(probability=True) : avertissement de dépréciation déjà noté en P2.4
            warnings.filterwarnings("ignore", message="The `probability` parameter")
            pipe.fit(X.iloc[tr], y_arr[tr])
            fit_s = time.time() - t0
            proba = pipe.predict_proba(X.iloc[va])[:, 1]
        m = compute_metrics(y_arr[va], proba)
        rows.append({"model": key, "split": i, "repeat": i // n_splits, "fold": i % n_splits,
                     "n_val": len(va), "n_fraud_val": int(y_arr[va].sum()), **m, "fit_time_s": fit_s})
        pd.DataFrame(rows).to_csv(partial, index=False)
        print(f"  pli {i + 1}/{total} : PR-AUC = {m['pr_auc']:.4f} ({fit_s:.0f} s)")
    res = pd.DataFrame(rows)
    res.to_csv(final, index=False)
    partial.unlink(missing_ok=True)
    return res


def check_pairing(df, models, n_blocks):
    """Vérifie que les données sont bien APPARIÉES : mêmes plis, mêmes effectifs, aucune valeur manquante."""
    problems = []
    for m in models:
        sub = df[df["model"] == m]
        if sorted(sub["split"]) != list(range(n_blocks)):
            problems.append(f"{m} : plis manquants ou en double ({len(sub)} lignes au lieu de {n_blocks})")
    ref = df[df["model"] == models[0]].set_index("split")[["n_val", "n_fraud_val"]]
    for m in models[1:]:
        cur = df[df["model"] == m].set_index("split")[["n_val", "n_fraud_val"]]
        if not cur.equals(ref.reindex(cur.index)):
            problems.append(f"{m} : plis différents de {models[0]} (effectifs de validation différents)")
    if df.isna().any().any():
        problems.append("valeurs manquantes dans les scores")
    return problems


# =============================================================================================
# 2. Statistiques descriptives et test de Friedman
# =============================================================================================
def pivot_scores(df, metric, models=None):
    """Lignes = plis (blocs), colonnes = modèles : c'est la forme « appariée » attendue par les tests."""
    P = df.pivot(index="split", columns="model", values=metric)
    return P[[m for m in (models or MODELS) if m in P.columns]]


def ranks_of(P, metric):
    """Rang de chaque modèle dans chaque pli (1 = meilleur ; ex æquo = rang moyen)."""
    return P.rank(axis=1, ascending=metric in LOWER_IS_BETTER, method="average")


def descriptive(P, metric):
    r = ranks_of(P, metric)
    out = pd.DataFrame({"mean": P.mean(), "std": P.std(ddof=1), "median": P.median(),
                        "mean_rank": r.mean(), "wins": (r == 1).sum()})
    return out.sort_values("mean_rank")


def friedman(P):
    """Test global. H0 : les k modèles ont la même distribution de performance.
    Retourne aussi W de Kendall (taille d'effet) et la version corrigée d'Iman-Davenport."""
    N, k = P.shape
    chi2, p = stats.friedmanchisquare(*[P[c].to_numpy() for c in P.columns])
    denom = N * (k - 1) - chi2
    ff = (N - 1) * chi2 / denom if denom > 0 else np.inf
    p_ff = stats.f.sf(ff, k - 1, (k - 1) * (N - 1)) if np.isfinite(ff) else 0.0
    return {"chi2": float(chi2), "df": k - 1, "p": float(p), "N": N, "k": k,
            "kendall_w": float(chi2 / (N * (k - 1))), "iman_davenport_F": float(ff), "iman_davenport_p": float(p_ff)}


# =============================================================================================
# 3. Wilcoxon + Holm, tailles d'effet, intervalles de confiance
# =============================================================================================
def holm_adjust(p):
    """p-values ajustées par la méthode de Holm (descendante, monotone). Contrôle le risque d'erreur global."""
    p = np.asarray(p, dtype=float)
    m = len(p)
    adj, running = np.empty(m), 0.0
    for rank, idx in enumerate(np.argsort(p)):
        running = max(running, min(1.0, (m - rank) * p[idx]))
        adj[idx] = running
    return adj


def cohens_dz(d):
    """d de Cohen pour échantillons appariés : moyenne des différences / écart-type des différences."""
    sd = np.std(d, ddof=1)
    return float(np.mean(d) / sd) if sd > 0 else (0.0 if np.mean(d) == 0 else np.inf)


def rank_biserial(d):
    """Taille d'effet associée à Wilcoxon, entre -1 et 1 (0 = aucun effet)."""
    d = d[d != 0]
    if len(d) == 0:
        return 0.0
    r = stats.rankdata(np.abs(d))
    wp, wm = r[d > 0].sum(), r[d < 0].sum()
    return float((wp - wm) / (wp + wm))


def bootstrap_ci(x, n_boot=10_000, seed=SEED, level=0.95):
    """IC par percentiles du bootstrap de la moyenne (rééchantillonnage des plis)."""
    rng = np.random.default_rng(seed)
    x = np.asarray(x, dtype=float)
    means = x[rng.integers(0, len(x), size=(n_boot, len(x)))].mean(axis=1)
    a = (1 - level) / 2 * 100
    return float(np.percentile(means, a)), float(np.percentile(means, 100 - a))


def nadeau_bengio(x, n_splits, level=0.95):
    """Correction de Nadeau & Bengio (2003) : en validation croisée, les plis partagent des données
    d'entraînement, donc la variance est sous-estimée. On la corrige par le facteur (1/J + n_test/n_train).
    Renvoie (écart-type corrigé de la moyenne, demi-largeur de l'IC, J)."""
    x = np.asarray(x, dtype=float)
    J = len(x)
    se = float(np.sqrt((1 / J + 1 / (n_splits - 1)) * np.var(x, ddof=1)))
    return se, float(stats.t.ppf(1 - (1 - level) / 2, J - 1) * se), J


def pairwise_tests(P, metric, n_splits, alpha=0.05, n_boot=10_000, seed=SEED):
    """Les k(k-1)/2 comparaisons par paires. mean_diff > 0 : A meilleur que B (sens corrigé pour le Brier).
    Test principal : Wilcoxon signé apparié, corrigé par Holm.
    Test de sensibilité : t corrigé de Nadeau-Bengio, aussi corrigé par Holm."""
    order = list(descriptive(P, metric).index)          # A est toujours le mieux classé des deux
    sign = -1.0 if metric in LOWER_IS_BETTER else 1.0
    rows = []
    for a, b in combinations(order, 2):
        d = sign * (P[a] - P[b]).to_numpy()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                w = stats.wilcoxon(d, zero_method="wilcox", alternative="two-sided")
                W, p = float(w.statistic), float(w.pvalue)
            except ValueError:                           # toutes les différences sont nulles
                W, p = np.nan, 1.0
        lo, hi = bootstrap_ci(d, n_boot, seed)
        se, _, J = nadeau_bengio(d, n_splits)
        if se > 0:
            p_nb = float(2 * stats.t.sf(abs(d.mean() / se), J - 1))
        else:
            p_nb = 1.0 if d.mean() == 0 else 0.0
        rows.append({"A": a, "B": b, "mean_diff": d.mean(), "ci_low": lo, "ci_high": hi, "W": W, "p_raw": p,
                     "cohen_dz": cohens_dz(d), "rank_biserial": rank_biserial(d), "p_nb": p_nb})
    res = pd.DataFrame(rows)
    res["p_holm"] = holm_adjust(res["p_raw"])
    res["significant"] = res["p_holm"] < alpha
    res["p_nb_holm"] = holm_adjust(res["p_nb"])
    res["significant_nb"] = res["p_nb_holm"] < alpha
    return res.sort_values("p_holm").reset_index(drop=True)


def ci_per_model(P, n_splits, n_boot=10_000, seed=SEED):
    rows = {}
    for c in P.columns:
        x = P[c].to_numpy()
        lo, hi = bootstrap_ci(x, n_boot, seed)
        se, half, _ = nadeau_bengio(x, n_splits)
        rows[c] = {"mean": x.mean(), "ci_low": lo, "ci_high": hi,
                   "ci_low_nb": x.mean() - half, "ci_high_nb": x.mean() + half}
    return pd.DataFrame(rows).T


def analyze_metric(df, metric, n_splits, models=None, alpha=0.05, n_boot=10_000, seed=SEED):
    """Toute l'analyse pour UNE métrique (la principale, puis les métriques de contrôle)."""
    P = pivot_scores(df, metric, models)
    return {"metric": metric, "P": P, "descriptive": descriptive(P, metric), "friedman": friedman(P),
            "ci": ci_per_model(P, n_splits, n_boot, seed),
            "pairwise": pairwise_tests(P, metric, n_splits, alpha, n_boot, seed)}


def p_between(pairwise, a, b, col="p_holm"):
    row = pairwise[((pairwise.A == a) & (pairwise.B == b)) | ((pairwise.A == b) & (pairwise.B == a))]
    return float(row.iloc[0][col])


def fmt_p(p):
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


def p_text(p, name="p"):
    """« p < 0.001 » ou « p = 0.042 » (le signe égal n'a de sens que pour une valeur exacte)."""
    return f"{name} {fmt_p(p)}" if p < 0.001 else f"{name} = {p:.3f}"


# =============================================================================================
# 4. Règle de décision du champion (à figer AVANT de lire les résultats)
# =============================================================================================
DECISION_RULE = [
    "1. Métrique principale fixée à l'avance : PR-AUC (adaptée aux classes très déséquilibrées).",
    "2. Si le test de Friedman n'est pas significatif (p >= 0,05) : aucun modèle n'est démontré meilleur, "
    "les 5 sont candidats. Sinon, candidats = le meilleur rang moyen + tout modèle qui n'en est pas "
    "significativement différent (Wilcoxon-Holm, p_Holm >= 0,05).",
    "3. Filtre dur : latence p95 mesurée en P2.4 < 120 ms (SLO du tableau de bord).",
    "4. Parmi les candidats restants, départage dans cet ordre : (a) qualité des probabilités : on ne garde que les "
    "modèles NON significativement moins bons (Brier, Wilcoxon-Holm) que celui au Brier moyen le plus bas, car les "
    "seuils 0,5 / 0,9 de la règle de décision et le conformal de P2.6 reposent sur des probabilités fiables ; "
    "(b) latence p95 la plus basse ; (c) temps d'entraînement le plus court. Un écart non significatif ne départage "
    "pas : on passe au critère suivant.",
    "5. ROC-AUC, MCC et F1 ne servent QUE de contrôle de robustesse : ils ne changent pas la décision.",
]


def decide_champion(primary, brier_pairwise, brier_mean, fit_time_s, latency_p95_ms=None, slo_ms=120.0,
                    alpha=0.05, names=None):
    """Applique DECISION_RULE. brier_pairwise = résultat de pairwise_tests pour le Brier."""
    nm = (lambda m: names[m]) if names else (lambda m: m)
    nl = lambda ms: "[" + ", ".join(nm(m) for m in ms) + "]"
    desc, pw, fr = primary["descriptive"], primary["pairwise"], primary["friedman"]
    models = list(desc.index)
    best = models[0]
    steps = []
    # --- 2. candidats : indiscernables du meilleur rang moyen
    if fr["p"] < alpha:
        cands = [best] + [m for m in models[1:] if p_between(pw, best, m) >= alpha]
        steps.append(f"Friedman significatif ({p_text(fr['p'])}). Meilleur rang moyen : {nm(best)}. "
                     f"Candidats = {nl(cands)}.")
    else:
        cands = models[:]
        steps.append(f"Friedman NON significatif ({p_text(fr['p'])}) : les 5 modèles sont candidats.")
    excluded = {m: f"significativement moins bon que {nm(best)} ({p_text(p_between(pw, best, m), 'p_Holm')})"
                for m in models if m not in cands}
    # --- 3. filtre latence
    if latency_p95_ms:
        ok = [m for m in cands if latency_p95_ms.get(m, 0) < slo_ms]
        if ok:
            for m in set(cands) - set(ok):
                excluded[m] = f"latence p95 {latency_p95_ms[m]} ms >= {slo_ms:g} ms"
            cands = ok
        steps.append(f"Filtre latence p95 < {slo_ms:g} ms : candidats restants = {nl(cands)}.")
    # --- 4a. qualité des probabilités (Brier), seulement si l'écart est démontré
    if len(cands) > 1:
        top = min(cands, key=lambda m: brier_mean[m])
        keep = [m for m in cands if m == top or p_between(brier_pairwise, top, m) >= alpha]
        for m in set(cands) - set(keep):
            excluded[m] = (f"probabilités significativement moins fiables que {nm(top)} "
                           f"(Brier, {p_text(p_between(brier_pairwise, top, m), 'p_Holm')})")
        if len(keep) < len(cands):
            steps.append(f"Brier : {nm(top)} est le meilleur et {nl(set(cands) - set(keep))} sont significativement moins "
                         f"bons -> restent {nl(keep)}.")
        else:
            steps.append(f"Brier : aucun écart significatif entre {nl(cands)} (meilleur : {nm(top)}) : ce critère ne départage pas.")
        cands = keep
    table = pd.DataFrame({"brier_moyen": {m: brier_mean[m] for m in cands},
                          "latence_p95_ms": {m: (latency_p95_ms or {}).get(m, np.nan) for m in cands},
                          "entrainement_s": {m: fit_time_s[m] for m in cands}})
    # --- 4b/4c. latence puis temps d'entraînement
    table = table.sort_values(["latence_p95_ms", "entrainement_s"], na_position="last")
    champion = table.index[0]
    if len(cands) > 1:
        steps.append(f"Égalité statistique entre {nl(cands)} : départage par latence p95 puis temps d'entraînement "
                     f"-> {nm(champion)}.")
    else:
        steps.append(f"Un seul candidat : {nm(champion)}.")
    return {"champion": champion, "best_by_rank": best, "candidates": cands, "excluded": excluded,
            "tie_break_table": table, "steps": steps}


# =============================================================================================
# 5. Figures
# =============================================================================================
def plot_boxplot(P, names, metric_label, higher_is_better=True, ax=None):
    import matplotlib.pyplot as plt
    ax = ax or plt.subplots(figsize=(8, 4.5))[1]
    order = list(P.mean().sort_values(ascending=not higher_is_better).index)
    ax.boxplot([P[m] for m in order], showmeans=True, meanprops={"marker": "D", "markerfacecolor": "white",
                                                                  "markeredgecolor": "black"})
    rng = np.random.default_rng(0)
    for i, m in enumerate(order, start=1):
        ax.scatter(i + rng.normal(0, 0.06, len(P)), P[m], s=8, alpha=0.35, color="tab:blue", zorder=3)
    ax.set_xticks(range(1, len(order) + 1), [names[m] for m in order], rotation=20, ha="right")
    ax.set_title(f"{metric_label} par pli (50 plis ; losange = moyenne)")
    return ax


def plot_holm_heatmap(pairwise, order, names, alpha=0.05, ax=None):
    import matplotlib.pyplot as plt
    ax = ax or plt.subplots(figsize=(6.5, 5))[1]
    k = len(order)
    M = np.full((k, k), np.nan)
    for i, a in enumerate(order):
        for j, b in enumerate(order):
            if i != j:
                M[i, j] = p_between(pairwise, a, b)
    im = ax.imshow(np.where(np.isnan(M), np.nan, np.minimum(M, 0.2)), cmap="Blues_r", vmin=0, vmax=0.2)
    for i in range(k):
        for j in range(k):
            if i == j:
                ax.text(j, i, "-", ha="center", va="center", color="gray")
            else:
                sig = M[i, j] < alpha
                ax.text(j, i, fmt_p(M[i, j]), ha="center", va="center", fontsize=9,
                        fontweight="bold" if sig else "normal", color="white" if sig else "black")
    ax.set_xticks(range(k), [names[m] for m in order], rotation=30, ha="right")
    ax.set_yticks(range(k), [names[m] for m in order])
    ax.set_title(f"p-values Wilcoxon corrigées (Holm)\ngras / foncé = significatif (< {alpha})")
    return ax


def indistinguishable_groups(order, pairwise, alpha=0.05):
    """Groupes maximaux de modèles consécutifs (par rang) deux à deux NON significativement différents."""
    k = len(order)
    groups = []
    for i in range(k):
        j = i
        while j + 1 < k and all(p_between(pairwise, order[a], order[j + 1]) >= alpha for a in range(i, j + 1)):
            j += 1
        if j > i and not any(g[0] <= i and j <= g[1] for g in groups):
            groups.append((i, j))
    return groups


def critical_difference(k, N):
    """Distance critique de Nemenyi (alpha = 0,05) : deux rangs moyens plus proches que CD ne sont pas distincts."""
    return NEMENYI_Q05[k] * np.sqrt(k * (k + 1) / (6 * N))


def plot_cd_diagram(mean_ranks, names, pairwise, N, alpha=0.05, ax=None):
    """Diagramme de différence critique : rang moyen de chaque modèle ; une barre relie les modèles dont
    la différence N'EST PAS significative (Wilcoxon-Holm, cohérent avec le test principal)."""
    import matplotlib.pyplot as plt
    items = sorted(mean_ranks.items(), key=lambda kv: kv[1])
    order = [m for m, _ in items]
    k = len(order)
    if ax is None:
        fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.set_xlim(0.7, k + 0.3)
    ax.set_ylim(-0.2 - 0.18 * k, 1.9)
    ax.axis("off")
    ax.plot([1, k], [0, 0], color="black", lw=1)
    for t in range(1, k + 1):
        ax.plot([t, t], [0, 0.06], color="black", lw=1)
        ax.text(t, -0.1, str(t), ha="center", va="top", fontsize=9)
    for n, (m, r) in enumerate(items):
        h = 0.45 + 0.4 * (n % 3)
        ax.plot([r, r], [0, h], color="gray", lw=0.8)
        ax.text(r, h + 0.03, f"{names[m]}\n{r:.2f}", ha="center", va="bottom", fontsize=8.5)
    for g, (i, j) in enumerate(indistinguishable_groups(order, pairwise, alpha)):
        y = -0.35 - 0.12 * g
        ax.plot([items[i][1] - 0.04, items[j][1] + 0.04], [y, y], color="tab:red", lw=3, solid_capstyle="round")
    cd = critical_difference(k, N) if k in NEMENYI_Q05 else None
    if cd:
        ax.plot([1, 1 + cd], [1.75, 1.75], color="black", lw=1.5)
        ax.text(1 + cd / 2, 1.8, f"CD = {cd:.2f} (Nemenyi)", ha="center", va="bottom", fontsize=8.5)
    ax.set_title("Rangs moyens (1 = meilleur). Une barre rouge relie les modèles NON significativement différents",
                 fontsize=10)
    return ax


def plot_forest(pairwise, reference, names, ax=None):
    """Différence moyenne de PR-AUC entre `reference` et chaque autre modèle, avec IC 95 % bootstrap."""
    import matplotlib.pyplot as plt
    ax = ax or plt.subplots(figsize=(7, 3.5))[1]
    rows = []
    for _, r in pairwise.iterrows():
        if reference == r.A:
            rows.append((r.B, r.mean_diff, r.ci_low, r.ci_high, r.p_holm))
        elif reference == r.B:
            rows.append((r.A, -r.mean_diff, -r.ci_high, -r.ci_low, r.p_holm))
    rows.sort(key=lambda t: t[1])
    for y, (m, d, lo, hi, p) in enumerate(rows):
        col = "tab:red" if p < 0.05 else "gray"
        ax.plot([lo, hi], [y, y], color=col, lw=2)
        ax.plot(d, y, "o", color=col)
    ax.axvline(0, color="black", lw=1, ls="--")
    ax.set_yticks(range(len(rows)), [names[m] for m, *_ in rows])
    ax.set_xlabel(f"Différence moyenne ({names[reference]} - autre) ; rouge = significatif (Holm)")
    ax.set_title(f"{names[reference]} contre chacun des autres modèles (IC 95 % bootstrap)")
    return ax


# =============================================================================================
# 6. Export JSON (contrat avec P3 et P4)
# =============================================================================================
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, pd.DataFrame):
        return _clean(o.reset_index().to_dict("records"))
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (np.bool_, bool)):
        return bool(o)
    return o


def metric_block(res):
    """Version JSON d'une analyse (une métrique)."""
    return {"friedman": res["friedman"],
            "descriptive": res["descriptive"].to_dict("index"),
            "ci": res["ci"].to_dict("index"),
            "pairwise": res["pairwise"].to_dict("records")}


def write_json(path, payload):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(_clean(payload), indent=2, ensure_ascii=False), encoding="utf-8")


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
