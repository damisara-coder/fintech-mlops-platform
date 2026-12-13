"""Implémentation de RÉFÉRENCE du bloc « incertitude » pour le service FastAPI (P3).

Python pur : aucune dépendance (ni numpy, ni MAPIE, ni XGBoost). P3 peut COPIER ce fichier tel quel dans
mlops-serving/app/uncertainty.py, charger artifacts/uncertainty/uncertainty.json (clé "params") et appeler :

    result = apply(probabilite_brute_du_modele, params)

Le résultat contient exactement les champs du contrat /predict (docs/contracts/predict-contract.json) :
prediction, probability, uncertainty_score, is_uncertain, interval, plus `decision` (règle du risk-service, §4).

Vérification : artifacts/uncertainty/golden_cases.json contient des entrées / sorties attendues. Le test
PyTest de P3 doit les retrouver à 1e-9 près (voir docs/contracts/uncertainty-contract.md).
"""
import math
from bisect import bisect_left

EPS = 1e-12


def _logit(p):
    p = min(max(float(p), EPS), 1.0 - EPS)
    return math.log(p / (1.0 - p))


def calibrate(s, cal):
    """Probabilité brute -> probabilité calibrée. cal = params["calibration"]."""
    method = cal["method"]
    if method == "none":
        return s
    if method == "platt":
        z = cal["coef"] * _logit(s) + cal["intercept"]
        return 1.0 / (1.0 + math.exp(-z)) if z > -700 else 0.0
    if method == "isotonic":                      # interpolation linéaire entre les paliers, bornée aux extrémités
        xs, ys = cal["x"], cal["y"]
        if s <= xs[0]:
            return ys[0]
        if s >= xs[-1]:
            return ys[-1]
        i = bisect_left(xs, s)
        if xs[i] == s:
            return ys[i]
        x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
        return y0 + (y1 - y0) * (s - x0) / (x1 - x0)
    raise ValueError(f"méthode de calibration inconnue : {method}")


def prediction_set(s, params):
    """Ensemble de prédiction conforme (classe conditionnelle). Retourne (legit_plausible, fraud_plausible)."""
    return s <= params["t_legit"], s >= params["t_fraud"]


def uncertainty_score(s, params, is_uncertain):
    """Score dans [0, 1]. Convention : score > 0.5  <=>  is_uncertain. Maximum au milieu de la zone d'indécision
    (en log-odds), décroissant vers 0 quand on s'en éloigne."""
    z = _logit(s)
    z_lo, z_hi = params["zone"]["z_lo"], params["zone"]["z_hi"]
    if is_uncertain:
        w = (z - z_lo) / (z_hi - z_lo) if z_hi > z_lo else 0.5
        w = min(max(w, 0.0), 1.0)
        h = 1.0 - abs(2.0 * w - 1.0)
        return 0.5 + 0.5 * max(h, 1e-6)
    width = max(z_hi - z_lo, 1.0)
    dist = max(z_lo - z, z - z_hi, 0.0)
    return 0.5 * max(0.0, 1.0 - dist / width)


def interval(s, params):
    """Intervalle de confiance à 95 % (Wilson) de la fréquence RÉELLE de fraude parmi les transactions de
    score comparable dans le lot de calibration. Étendu pour toujours contenir s."""
    b = params["interval_bins"]
    i = bisect_left(b["upper_edges"], s)
    return [min(b["lo"][i], s), max(b["hi"][i], s)]


def decision(s, is_uncertain, rule):
    """Règle du risk-service (§4 du cadrage) : incertain -> revue ; p >= hi -> bloqué ; p <= lo -> approuvé ;
    sinon revue (zone grise)."""
    if is_uncertain:
        return "HUMAN_REVIEW"
    if s >= rule["block_if_p_ge"]:
        return "BLOCKED"
    if s <= rule["approve_if_p_le"]:
        return "APPROVED"
    return "HUMAN_REVIEW"


def apply(p_raw, params):
    """Point d'entrée : probabilité brute du modèle -> champs du contrat /predict (+ decision)."""
    s = min(max(calibrate(float(p_raw), params["calibration"]), 0.0), 1.0)
    legit_in, fraud_in = prediction_set(s, params)
    unc = legit_in == fraud_in                    # taille de l'ensemble différente de 1 (0 ou 2 classes)
    return {
        "prediction": int(s >= 0.5),
        "probability": s,
        "uncertainty_score": uncertainty_score(s, params, unc),
        "is_uncertain": bool(unc),
        "interval": interval(s, params),
        "decision": decision(s, unc, params["decision_rule"]),
    }
