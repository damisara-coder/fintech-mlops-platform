"""Quantification d'incertitude (P2.6, tâche T4) : calibration + conformal prediction à classe conditionnelle.

S'appuie sur le travail déjà fait :
- data_prep.py (P2.2), benchmark.py (P2.4) : mêmes lots, mêmes pipelines ;
- stat_validation.py (P2.5)                 : champion retenu, écriture JSON ;
- la règle de décision du risk-service de P1 (cadrage §4) : p >= 0,90 bloqué, p <= 0,50 approuvé, sinon revue.

Idée centrale : le lot de calibration (jamais vu à l'entraînement) sert à apprendre DEUX seuils de score,
un par classe. Une transaction dont le score est plausible pour les deux classes, ou pour aucune, est
« incertaine » et part en revue humaine. Le moteur conformal est MAPIE ; une version numpy identique
(vérifiée) sert à produire les seuils qui seront livrés à P3, qui n'aura donc rien à installer.

Dépendances : numpy, pandas, scipy, scikit-learn, matplotlib (déjà installées) ; mapie (optionnel, pour la
vérification croisée : pip install mapie==1.6.0).
"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold

from src import uncertainty_serving_reference as ref
from src.data_prep import SEED

EPS = 1e-12
APPROVED, REVIEW, BLOCKED = 0, 1, 2
DECISION_NAMES = {APPROVED: "APPROVED", REVIEW: "HUMAN_REVIEW", BLOCKED: "BLOCKED"}

# ----------------------------------------------------------------------------------------------
# Règle de choix de alpha, FIGÉE AVANT de voir les résultats
# ----------------------------------------------------------------------------------------------
BUDGET_REVIEW = 0.017          # part maximale du volume envoyée en revue humaine (cadrage §4.1 / ADR-002)
ALPHA_FRAUD_MAX = 0.30         # on ne promet jamais moins de 70 % de couverture sur la classe fraude
P1_BLOCK, P1_APPROVE = 0.90, 0.50
GRID_ALPHA_LEGIT = [0.05, 0.02, 0.01, 0.005, 0.002, 0.001, 0.0005, 0.0002]
GRID_ALPHA_FRAUD = [0.02, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40]

DECISION_RULE_UNC = [
    "1. Les probabilités sont calibrées (Platt ou isotonique) SEULEMENT si le Brier s'améliore de façon "
    "significative (Wilcoxon apparié, p < 0,05) en validation croisée sur le lot de calibration ; sinon on garde "
    "les probabilités brutes du champion.",
    "2. Le conformal est à classe conditionnelle : un seuil pour les légitimes (alpha_legit) et un pour les "
    "fraudes (alpha_fraude). Un alpha unique est inadapté à 0,17 % de fraudes (démontré dans le notebook).",
    f"3. Contrainte de budget : taux de revue humaine <= {BUDGET_REVIEW:.1%} du volume (cible du cadrage), "
    f"avec alpha_fraude <= {ALPHA_FRAUD_MAX} (couverture des fraudes >= {1 - ALPHA_FRAUD_MAX:.0%}).",
    "4. Parmi les couples (alpha_legit, alpha_fraude) respectant la contrainte, on retient celui qui réduit le "
    "plus les erreurs des décisions automatiques (validation croisée répétée sur le lot de calibration), puis, à "
    "égalité, celui qui envoie le moins de transactions en revue.",
    "5. Le lot de TEST n'est utilisé qu'UNE fois, à la fin, pour valider. Aucun réglage après l'avoir regardé.",
]


# =============================================================================================
# 1. Calibration des probabilités
# =============================================================================================
def logit(p):
    p = np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)
    return np.log(p / (1 - p))


class Calibrator:
    """method : 'none' (identité), 'platt' (régression logistique sur le logit) ou 'isotonic'."""

    def __init__(self, method="none"):
        self.method = method

    def fit(self, p, y):
        p, y = np.asarray(p, float), np.asarray(y)
        if self.method == "platt":
            self.lr_ = LogisticRegression(C=1e6, max_iter=1000).fit(logit(p).reshape(-1, 1), y)
        elif self.method == "isotonic":
            self.iso_ = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(p, y)
        elif self.method != "none":
            raise ValueError(self.method)
        return self

    def predict(self, p):
        p = np.asarray(p, float)
        if self.method == "platt":
            return self.lr_.predict_proba(logit(p).reshape(-1, 1))[:, 1]
        if self.method == "isotonic":
            return self.iso_.predict(p)
        return p

    def params(self):
        """Forme JSON lue par uncertainty_serving_reference.calibrate."""
        if self.method == "platt":
            return {"method": "platt", "coef": float(self.lr_.coef_[0, 0]), "intercept": float(self.lr_.intercept_[0])}
        if self.method == "isotonic":
            return {"method": "isotonic", "x": self.iso_.X_thresholds_.tolist(), "y": self.iso_.y_thresholds_.tolist()}
        return {"method": "none"}


def compare_calibrators(p, y, n_splits=5, n_repeats=5, seed=SEED):
    """Brier et log-loss de chaque méthode, mesurés HORS ÉCHANTILLON (le calibrateur est appris sur 4 plis du
    lot de calibration et évalué sur le 5e), répété n_repeats fois."""
    p, y = np.asarray(p, float), np.asarray(y)
    cv = RepeatedStratifiedKFold(n_splits=n_splits, n_repeats=n_repeats, random_state=seed)
    rows = []
    for i, (tr, va) in enumerate(cv.split(p, y)):
        for m in ["none", "platt", "isotonic"]:
            q = np.clip(Calibrator(m).fit(p[tr], y[tr]).predict(p[va]), 1e-15, 1 - 1e-15)
            rows.append({"block": i, "method": m, "brier": brier_score_loss(y[va], q), "logloss": log_loss(y[va], q, labels=[0, 1])})
    return pd.DataFrame(rows)


def choose_calibrator(cmp, alpha=0.05):
    """Règle 1 : on ne calibre que si l'amélioration du Brier est significative. Retourne (méthode, tableau)."""
    P = cmp.pivot(index="block", columns="method", values="brier")
    out, best = [], "none"
    for m in ["platt", "isotonic"]:
        d = (P["none"] - P[m]).to_numpy()             # > 0 : la méthode améliore le Brier
        try:
            pval = float(stats.wilcoxon(d, zero_method="wilcox").pvalue)
        except ValueError:
            pval = 1.0
        out.append({"méthode": m, "Brier moyen": P[m].mean(), "Brier sans calibration": P["none"].mean(),
                    "amélioration moyenne": d.mean(), "plis améliorés": f"{(d > 0).sum()}/{len(d)}", "p (Wilcoxon)": pval,
                    "adoptée": bool(d.mean() > 0 and pval < alpha)})
    table = pd.DataFrame(out)
    ok = table[table["adoptée"]]
    if not ok.empty:
        best = ok.sort_values("Brier moyen").iloc[0]["méthode"]
    return best, table


def oof_calibrated(p, y, method, n_splits=5, seed=SEED):
    """Scores calibrés « hors échantillon » (validation croisée) : à utiliser pour apprendre les seuils conformes
    si un calibrateur est adopté, afin que le calibrateur n'ait jamais vu les points qui servent aux seuils."""
    p, y = np.asarray(p, float), np.asarray(y)
    if method == "none":
        return p.copy()
    out = np.empty_like(p)
    for tr, va in StratifiedKFold(n_splits, shuffle=True, random_state=seed).split(p, y):
        out[va] = Calibrator(method).fit(p[tr], y[tr]).predict(p[va])
    return out


# =============================================================================================
# 2. Conformal à classe conditionnelle (Mondrian)
# =============================================================================================
def thresholds_from_sorted(s_legit_sorted, s_fraud_sorted, a_legit, a_fraud):
    """Seuils conformes. Légitime plausible si score <= t_legit ; fraude plausible si score >= t_fraud.
    Garantie : couverture >= 1 - alpha DANS CHAQUE CLASSE (échangeabilité)."""
    n0, n1 = len(s_legit_sorted), len(s_fraud_sorted)
    k0 = int(np.ceil((n0 + 1) * (1 - a_legit)))
    t_legit = float(s_legit_sorted[k0 - 1]) if k0 <= n0 else np.inf
    i1 = int(np.floor((n1 + 1) * a_fraud))
    t_fraud = float(s_fraud_sorted[i1 - 1]) if i1 >= 1 else -np.inf
    return t_legit, t_fraud


def mondrian_thresholds(s, y, a_legit, a_fraud):
    s, y = np.asarray(s, float), np.asarray(y)
    return thresholds_from_sorted(np.sort(s[y == 0]), np.sort(s[y == 1]), a_legit, a_fraud)


def conformal_sets(s, t_legit, t_fraud):
    s = np.asarray(s, float)
    return s <= t_legit, s >= t_fraud


def uncertain_mask(s, t_legit, t_fraud):
    legit_in, fraud_in = conformal_sets(s, t_legit, t_fraud)
    return legit_in == fraud_in                       # ensemble vide ou à deux classes


class ScoreClassifier(ClassifierMixin, BaseEstimator):
    """Enveloppe minimale : la « feature » est le score de fraude déjà calculé. Permet d'utiliser MAPIE
    (qui attend un classifieur) sur des scores précalculés."""

    def fit(self, X=None, y=None):
        self.classes_ = np.array([0, 1])
        return self

    def predict_proba(self, X):
        s = np.asarray(X, float).reshape(-1)
        return np.column_stack([1 - s, s])

    def predict(self, X):
        return (np.asarray(X, float).reshape(-1) >= 0.5).astype(int)


def mapie_sets_marginal(s_cal, y_cal, s_new, alpha):
    """Ce que MAPIE donne « clé en main » : UN seuil pour tout le monde (couverture marginale)."""
    from mapie.classification import SplitConformalClassifier
    m = SplitConformalClassifier(estimator=ScoreClassifier().fit(), confidence_level=1 - alpha, conformity_score="lac", prefit=True)
    m.conformalize(np.asarray(s_cal, float).reshape(-1, 1), np.asarray(y_cal))
    sets = m.predict_set(np.asarray(s_new, float).reshape(-1, 1))[1]
    return sets[:, 0, 0], sets[:, 1, 0]


def mapie_sets_mondrian(s_cal, y_cal, s_new, a_legit, a_fraud):
    """Conformal à classe conditionnelle AVEC MAPIE : on conformalise séparément sur les légitimes puis sur les
    fraudes ; le seuil de chaque classe vient donc de ses propres exemples."""
    from mapie.classification import SplitConformalClassifier
    s_cal, y_cal = np.asarray(s_cal, float), np.asarray(y_cal)
    X_new, est, res = np.asarray(s_new, float).reshape(-1, 1), ScoreClassifier().fit(), {}
    for c, a in [(0, a_legit), (1, a_fraud)]:
        m = SplitConformalClassifier(estimator=est, confidence_level=1 - a, conformity_score="lac", prefit=True)
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=".*conformalization dataset has less labels.*")
            m.conformalize(s_cal[y_cal == c].reshape(-1, 1), y_cal[y_cal == c])
        res[c] = m.predict_set(X_new)[1][:, c, 0]
    return res[0], res[1]


# =============================================================================================
# 3. Règles de décision et métriques du SYSTÈME
# =============================================================================================
def decide_p1(s, unc, lo=P1_APPROVE, hi=P1_BLOCK):
    """Règle du risk-service de P1 (cadrage §4.1), appliquée telle quelle."""
    s = np.asarray(s, float)
    d = np.full(len(s), REVIEW)
    d[(s <= lo) & ~unc] = APPROVED
    d[(s >= hi) & ~unc] = BLOCKED
    return d


def decide_conformal(legit_in, fraud_in):
    """Variante : la classe de l'ensemble singleton décide, sans seuils 0,5 / 0,9."""
    d = np.full(len(legit_in), REVIEW)
    d[legit_in & ~fraud_in] = APPROVED
    d[fraud_in & ~legit_in] = BLOCKED
    return d


COUNT_KEYS = ["n", "n_fraud", "review", "base_err", "base_err_in_review", "auto_n", "auto_err",
              "fraud_review", "fraud_blocked", "fraud_approved", "legit_blocked"]


def system_counts(y, s, d, base_thr=0.5):
    """Comptages bruts (additionnables entre plis). Référence « sans abstention » : bloquer si score >= 0,5."""
    y, s, d = np.asarray(y), np.asarray(s, float), np.asarray(d)
    base_err = (s >= base_thr).astype(int) != y
    rev, auto = d == REVIEW, d != REVIEW
    auto_err = auto & ((d == BLOCKED).astype(int) != y)
    return {"n": len(y), "n_fraud": int(y.sum()), "review": int(rev.sum()), "base_err": int(base_err.sum()),
            "base_err_in_review": int((base_err & rev).sum()), "auto_n": int(auto.sum()), "auto_err": int(auto_err.sum()),
            "fraud_review": int((rev & (y == 1)).sum()), "fraud_blocked": int(((d == BLOCKED) & (y == 1)).sum()),
            "fraud_approved": int(((d == APPROVED) & (y == 1)).sum()), "legit_blocked": int(((d == BLOCKED) & (y == 0)).sum())}


def rates(c):
    div = lambda a, b: a / b if b else np.nan
    return {"review_rate": div(c["review"], c["n"]), "baseline_errors": c["base_err"],
            "errors_captured": div(c["base_err_in_review"], c["base_err"]),
            "auto_error_rate": div(c["auto_err"], c["auto_n"]),
            "baseline_error_rate": div(c["base_err"], c["n"]),
            "reduction": 1 - div(c["auto_err"], c["base_err"]),
            "fraud_recall_auto": div(c["fraud_blocked"], c["n_fraud"]),
            "fraud_review_share": div(c["fraud_review"], c["n_fraud"]),
            "fraud_approved_share": div(c["fraud_approved"], c["n_fraud"])}


def evaluate_grid(s, y, a_legit_grid=GRID_ALPHA_LEGIT, a_fraud_grid=GRID_ALPHA_FRAUD, rule="p1",
                  n_splits=5, n_repeats=10, seed=SEED):
    """Pour chaque couple (alpha_legit, alpha_fraude) : les seuils sont appris sur 4 plis du lot de calibration
    et le système est évalué sur le 5e (jamais sur les points qui ont servi aux seuils). Résultats moyennés sur
    n_repeats découpages ; colonnes *_lo / *_hi = percentiles 2,5 / 97,5 % entre répétitions."""
    s, y = np.asarray(s, float), np.asarray(y)
    cv = RepeatedStratifiedKFold(n_splits=n_splits, n_repeats=n_repeats, random_state=seed)
    acc = {}
    for i, (tr, va) in enumerate(cv.split(s, y)):
        rep = i // n_splits
        s0, s1 = np.sort(s[tr][y[tr] == 0]), np.sort(s[tr][y[tr] == 1])
        sv, yv = s[va], y[va]
        for a0 in a_legit_grid:
            for a1 in a_fraud_grid:
                t0, t1 = thresholds_from_sorted(s0, s1, a0, a1)
                le, fr = conformal_sets(sv, t0, t1)
                d = decide_p1(sv, le == fr) if rule == "p1" else decide_conformal(le, fr)
                c = system_counts(yv, sv, d)
                tot = acc.setdefault((rep, a0, a1), dict.fromkeys(COUNT_KEYS, 0))
                for k in COUNT_KEYS:
                    tot[k] += c[k]
    per_rep = pd.DataFrame([{"rep": r, "alpha_legit": a0, "alpha_fraud": a1, **rates(c)} for (r, a0, a1), c in acc.items()])
    keys = ["review_rate", "errors_captured", "auto_error_rate", "reduction", "fraud_recall_auto", "fraud_review_share", "fraud_approved_share"]
    g = per_rep.groupby(["alpha_legit", "alpha_fraud"])
    out = g[keys].mean().reset_index()
    for k in ["review_rate", "reduction"]:
        out[k + "_lo"] = g[k].quantile(0.025).to_numpy()
        out[k + "_hi"] = g[k].quantile(0.975).to_numpy()
    out["baseline_errors_per_rep"] = per_rep.groupby(["alpha_legit", "alpha_fraud"])["baseline_errors"].mean().to_numpy()
    return out


def select_alpha(grid, budget=BUDGET_REVIEW, a_fraud_max=ALPHA_FRAUD_MAX):
    """Applique la règle 3 + 4. Retourne (ligne choisie, candidats admissibles triés)."""
    ok = grid[(grid["review_rate"] <= budget) & (grid["alpha_fraud"] <= a_fraud_max)]
    if ok.empty:
        raise ValueError("Aucun couple ne respecte le budget de revue : élargir la grille ou revoir le budget.")
    ok = ok.sort_values(["reduction", "review_rate"], ascending=[False, True])
    return ok.iloc[0], ok


# =============================================================================================
# 4. Correspondance avec le contrat /predict : score d'incertitude, zone, intervalle
# =============================================================================================
def zone_bounds(t_legit, t_fraud):
    """Bornes (en log-odds) de la zone d'indécision. Les seuils infinis sont ramenés aux bornes [0, 1]."""
    lo, hi = min(t_legit, t_fraud), max(t_legit, t_fraud)
    clip = lambda t: min(max(t, 0.0), 1.0)
    return float(logit(clip(lo))), float(logit(clip(hi)))


def uncertainty_scores(s, t_legit, t_fraud):
    """Version vectorisée de uncertainty_serving_reference.uncertainty_score."""
    s = np.asarray(s, float)
    unc = uncertain_mask(s, t_legit, t_fraud)
    z, (z_lo, z_hi) = logit(s), zone_bounds(t_legit, t_fraud)
    w = np.clip((z - z_lo) / (z_hi - z_lo), 0, 1) if z_hi > z_lo else np.full(len(s), 0.5)
    inside = 0.5 + 0.5 * np.maximum(1 - np.abs(2 * w - 1), 1e-6)
    width = max(z_hi - z_lo, 1.0)
    outside = 0.5 * np.maximum(0.0, 1 - np.maximum.reduce([z_lo - z, z - z_hi, np.zeros_like(z)]) / width)
    return np.where(unc, inside, outside), unc


def wilson(k, n, level=0.95):
    z = stats.norm.ppf(1 - (1 - level) / 2)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def cp_interval(k, n, level=0.95):
    """Intervalle exact de Clopper-Pearson (proportion k/n)."""
    a = (1 - level) / 2
    lo = 0.0 if k == 0 else stats.beta.ppf(a, k, n - k + 1)
    hi = 1.0 if k == n else stats.beta.ppf(1 - a, k + 1, n - k)
    return float(lo), float(hi)


def reliability_bins(s, y, min_n=50, step=1.0, level=0.95):
    """Tranches de score (en log-odds) contenant au moins min_n transactions du lot de calibration ; pour chacune,
    IC de Wilson de la fréquence réelle de fraude. Sert d'« intervalle » dans le contrat."""
    s, y = np.asarray(s, float), np.asarray(y)
    z = logit(s)
    grid = np.arange(np.floor(z.min()), np.ceil(z.max()) + step, step)
    which = np.digitize(z, grid[1:-1], right=True)
    cnt = np.bincount(which, minlength=len(grid) - 1)
    edges_z, acc = [], 0
    for j, c in enumerate(cnt[:-1]):
        acc += c
        if acc >= min_n:
            edges_z.append(grid[j + 1])
            acc = 0
    upper = (1 / (1 + np.exp(-np.array(edges_z)))).tolist()          # bornes supérieures en espace score, croissantes
    while upper and (s > upper[-1]).sum() < min_n:                    # la dernière tranche doit être assez fournie
        upper.pop()
    idx = np.searchsorted(upper, s, side="left")                      # même convention que bisect_left du serving
    lo, hi, rows = [], [], []
    for b in range(len(upper) + 1):
        m = idx == b
        n, k = int(m.sum()), int(y[m].sum())
        if n == 0:
            lo.append(0.0), hi.append(1.0)
        else:
            a, c = wilson(k, n, level)
            lo.append(float(a)), hi.append(float(c))
        rows.append({"bin": b, "score_max": upper[b] if b < len(upper) else 1.0, "n": n, "frauds": k,
                     "freq_fraude": k / n if n else np.nan, "ic_bas": lo[-1], "ic_haut": hi[-1]})
    return {"upper_edges": upper, "lo": lo, "hi": hi}, pd.DataFrame(rows)


def build_params(calibrator, t_legit, t_fraud, bins):
    """Dictionnaire livré à P3 (clé « params » de uncertainty.json), lu par uncertainty_serving_reference."""
    z_lo, z_hi = zone_bounds(t_legit, t_fraud)
    return {"calibration": calibrator.params(),
            "t_legit": 2.0 if np.isinf(t_legit) else float(t_legit),       # +inf codé 2.0 (scores dans [0, 1])
            "t_fraud": -1.0 if np.isinf(t_fraud) else float(t_fraud),      # -inf codé -1.0
            "zone": {"z_lo": z_lo, "z_hi": z_hi},
            "interval_bins": bins,
            "decision_rule": {"approve_if_p_le": P1_APPROVE, "block_if_p_ge": P1_BLOCK}}


def golden_cases(params, extra=()):
    """Cas de test (entrée -> sortie attendue) pour que P3 vérifie son portage. Calculés avec le code de référence."""
    t0, t1 = params["t_legit"], params["t_fraud"]
    base = [0.0, 1e-9, 1e-6, 1e-4, t0 * 0.999, t0, t0 * 1.001, (t0 + t1) / 2, t1 * 0.999, t1, t1 * 1.001,
            0.3, 0.5, 0.5001, 0.7, 0.8999, 0.9, 0.95, 0.999, 1.0, *params["interval_bins"]["upper_edges"][:3], *extra]
    seen, cases = set(), []
    for p in base:
        p = float(min(max(p, 0.0), 1.0))
        if p in seen:
            continue
        seen.add(p)
        cases.append({"input_probability": p, "expected": ref.apply(p, params)})
    return cases


def check_reference_matches_vectorized(s, params, calibrator, tol=1e-9):
    """Le code de référence (Python pur, pour P3) doit donner EXACTEMENT les mêmes résultats que le code vectorisé
    utilisé dans ce notebook."""
    s = np.asarray(s, float)
    t0, t1 = params["t_legit"], params["t_fraud"]
    t0 = np.inf if t0 >= 2.0 else t0
    t1 = -np.inf if t1 <= -1.0 else t1
    sc = np.clip(calibrator.predict(s), 0, 1)
    u, unc = uncertainty_scores(sc, t0, t1)
    r = [ref.apply(float(p), params) for p in s]
    bad = {"probability": int(np.sum(np.abs(np.array([x["probability"] for x in r]) - sc) > tol)),
           "is_uncertain": int(np.sum([x["is_uncertain"] != bool(v) for x, v in zip(r, unc)])),
           "uncertainty_score": int(np.sum(np.abs(np.array([x["uncertainty_score"] for x in r]) - u) > tol)),
           "decision": int(np.sum(np.array([x["decision"] for x in r]) != np.array([DECISION_NAMES[v] for v in decide_p1(sc, unc)])))}
    return bad


# =============================================================================================
# 5. Validation : couverture, erreur selon l'incertitude, figures
# =============================================================================================
def coverage_law(n_cal, alpha, kind):
    """Loi EXACTE de la couverture conditionnelle au lot de calibration (scores sans égalité) : Beta(a, b).
    Le lot de calibration est lui-même un échantillon : la couverture réalisée varie autour de 1 - alpha.
    Retourne None si la couverture est triviale (= 100 %)."""
    if kind == "legit":
        k = int(np.ceil((n_cal + 1) * (1 - alpha)))
        return None if k > n_cal else (k, n_cal + 1 - k)
    i = int(np.floor((n_cal + 1) * alpha))
    return None if i < 1 else (n_cal + 1 - i, i)


def coverage_table(s, y, t_legit, t_fraud, a_legit, a_fraud, n_cal_legit, n_cal_fraud, level=0.95, alpha_test=0.05):
    """Couverture observée par classe sur de nouvelles données. Deux sources d'aléa : le lot de test (IC de
    Clopper-Pearson) ET le lot de calibration (loi bêta-binomiale). Le test de conformité tient compte des deux :
    p = probabilité d'observer une couverture au moins aussi basse SI la garantie tient."""
    legit_in, fraud_in = conformal_sets(s, t_legit, t_fraud)
    y = np.asarray(y)
    rows = []
    for name, mask, inn, a, n_cal, kind in [("légitimes", y == 0, legit_in, a_legit, n_cal_legit, "legit"),
                                            ("fraudes", y == 1, fraud_in, a_fraud, n_cal_fraud, "fraud")]:
        k, n = int(inn[mask].sum()), int(mask.sum())
        lo, hi = cp_interval(k, n, level)
        law = coverage_law(n_cal, a, kind)
        expected, p_low = (1.0, 1.0) if law is None else (law[0] / (law[0] + law[1]), float(stats.betabinom.cdf(k, n, *law)))
        rows.append({"classe": name, "n": n, "couverture observée": k / n, "IC95 bas": lo, "IC95 haut": hi,
                     "couverture visée (>=)": 1 - a, "couverture attendue": expected, "p (couverture trop basse)": p_low,
                     "garantie respectée": bool(p_low >= alpha_test)})
    return pd.DataFrame(rows)


def auc_with_ci(err, score, n_boot=1000, seed=SEED):
    err, score = np.asarray(err).astype(int), np.asarray(score, float)
    rng = np.random.default_rng(seed)
    auc = roc_auc_score(err, score)
    pos, neg = np.flatnonzero(err == 1), np.flatnonzero(err == 0)
    bs = []
    for _ in range(n_boot):
        idx = np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))])
        bs.append(roc_auc_score(err[idx], score[idx]))
    return float(auc), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def error_by_uncertainty(u, err, edges=(0, 0.25, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0001)):
    """Taux d'erreur du modèle brut (seuil 0,5) selon le score d'incertitude. Au-dessus de 0,5 : incertain."""
    u, err = np.asarray(u, float), np.asarray(err).astype(int)
    rows = []
    for a, b in zip(edges[:-1], edges[1:]):
        m = (u > a) & (u <= b) if a > 0 else (u >= a) & (u <= b)
        n, k = int(m.sum()), int(err[m].sum())
        lo, hi = cp_interval(k, n) if n else (np.nan, np.nan)
        rows.append({"tranche": f"]{a:g} ; {min(b, 1):g}]" if a > 0 else f"[0 ; {b:g}]", "n": n, "erreurs": k,
                     "taux d'erreur": k / n if n else np.nan, "IC95 bas": lo, "IC95 haut": hi})
    return pd.DataFrame(rows)


def plot_reliability(s, y, ax, label, min_n=50):
    """Courbe de fiabilité en échelle log (les probabilités sont concentrées près de 0)."""
    _, tab = reliability_bins(s, y, min_n=min_n)
    s, y = np.asarray(s, float), np.asarray(y)
    idx = np.searchsorted(tab["score_max"].to_numpy()[:-1], s, side="left")
    xs = np.array([s[idx == b].mean() if (idx == b).any() else np.nan for b in range(len(tab))])
    ok = (tab["n"] > 0) & (tab["freq_fraude"] > 0)
    ax.errorbar(xs[ok], tab.loc[ok, "freq_fraude"], yerr=[tab.loc[ok, "freq_fraude"] - tab.loc[ok, "ic_bas"],
                tab.loc[ok, "ic_haut"] - tab.loc[ok, "freq_fraude"]], fmt="o-", capsize=2, label=label)
    ax.plot([1e-6, 1], [1e-6, 1], "k--", lw=1, label="calibration parfaite")
    ax.set_xscale("log"), ax.set_yscale("log")
    ax.set_xlabel("probabilité prédite (moyenne de la tranche)"), ax.set_ylabel("fréquence réelle de fraude (IC 95 %)")
    ax.legend()
    return ax


def plot_grid_heatmaps(grid, selected=None, budget=BUDGET_REVIEW):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    for ax, col, title, fmt in [(axes[0], "review_rate", "Taux de revue humaine", "{:.1%}"),
                                (axes[1], "reduction", "Réduction des erreurs automatiques", "{:.0%}")]:
        M = grid.pivot(index="alpha_legit", columns="alpha_fraud", values=col).sort_index(ascending=False)
        im = ax.imshow(M.to_numpy(), cmap="viridis_r" if col == "review_rate" else "viridis", aspect="auto")
        ax.set_xticks(range(M.shape[1]), [f"{c:g}" for c in M.columns]), ax.set_yticks(range(M.shape[0]), [f"{r:g}" for r in M.index])
        for i, r in enumerate(M.index):
            for j, c in enumerate(M.columns):
                v = M.loc[r, c]
                bad = col == "review_rate" and v > budget
                ax.text(j, i, fmt.format(v), ha="center", va="center", fontsize=7.5, color="white" if not bad else "salmon")
                if selected is not None and r == selected["alpha_legit"] and c == selected["alpha_fraud"]:
                    ax.add_patch(plt.Rectangle((j - .5, i - .5), 1, 1, fill=False, ec="red", lw=3))
        ax.set_xlabel("alpha_fraude"), ax.set_ylabel("alpha_légitime"), ax.set_title(title + (f" (en rouge clair : > {budget:.1%})" if col == "review_rate" else ""))
    plt.tight_layout()
    return fig


def plot_tradeoff(grid, selected=None, budget=BUDGET_REVIEW, a_fraud_max=ALPHA_FRAUD_MAX, ax=None):
    import matplotlib.pyplot as plt
    ax = ax or plt.subplots(figsize=(7.5, 4.8))[1]
    ok = grid["alpha_fraud"] <= a_fraud_max
    ax.scatter(grid.loc[~ok, "review_rate"] * 100, grid.loc[~ok, "reduction"] * 100, s=14, c="lightgray", label=f"alpha_fraude > {a_fraud_max}")
    sc = ax.scatter(grid.loc[ok, "review_rate"] * 100, grid.loc[ok, "reduction"] * 100, s=22, c=np.log10(grid.loc[ok, "alpha_legit"]), cmap="plasma", label="admissibles")
    ax.axvline(budget * 100, color="red", ls="--", lw=1, label=f"budget {budget:.1%}")
    if selected is not None:
        ax.scatter([selected["review_rate"] * 100], [selected["reduction"] * 100], s=160, facecolors="none", edgecolors="red", lw=2.5, label="choix")
    ax.set_xscale("symlog", linthresh=0.1)
    ax.set_xlabel("transactions envoyées en revue (% du volume)"), ax.set_ylabel("erreurs automatiques évitées (%)")
    ax.set_title("Compromis charge de revue / erreurs évitées (couleur : log10 alpha_légitime)")
    plt.colorbar(sc, ax=ax, label="log10(alpha_légitime)"), ax.legend(fontsize=8)
    return ax
