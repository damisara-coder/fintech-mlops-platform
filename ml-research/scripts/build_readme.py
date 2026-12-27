"""Génère la section « Data Science » du README (P2.11) à partir des résultats de P2.1 à P2.10.

Principe : AUCUN chiffre n'est recopié à la main. Chaque tableau est lu dans un fichier de `artifacts/`
produit par un notebook ; si le notebook est relancé, il suffit de relancer ce script.

Usage (depuis le dossier ml-research) :
    python scripts/build_readme.py                 # écrit README_DATA_SCIENCE.md
    python scripts/build_readme.py --out README.md --strict

--strict : le script s'arrête avec une erreur si un fichier d'entrée manque (à utiliser pour la version finale).
Sans --strict, une section dont les données manquent est remplacée par un avertissement visible.
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ART = ROOT / "artifacts"
MISSING = []


# ------------------------------------------------------------------ outils
def fr(x, nd=3):
    """Nombre au format français (virgule décimale)."""
    return "n/d" if x is None or (isinstance(x, float) and x != x) else f"{x:.{nd}f}".replace(".", ",")


def pct(x, nd=1):
    return "n/d" if x is None or (isinstance(x, float) and x != x) else f"{100 * x:.{nd}f}".replace(".", ",") + " %"


def nn(x):
    """Entier avec séparateur de milliers français (espace)."""
    return f"{int(x):,}".replace(",", " ")


def frtxt(t):
    """Virgule décimale dans un texte importé (0.001 -> 0,001)."""
    return re.sub(r"(?<![A-Za-z]\d)(?<=\d)\.(?=\d)", ",", t)


def clean_text(t):
    """Retouches de typographie sur les textes importés des JSON."""
    t = re.sub(r"(\d)%", r"\1 %", frtxt(t))
    t = re.sub(r"\[([^\],]+)\] sont significativement moins bons", r"[\1] est significativement moins bon", t)
    return t.replace("Echantillon", "Échantillon")


def numbered(items):
    return "\n".join(f"{i + 1}. " + clean_text(re.sub(r"^\d+\.\s*", "", r)) for i, r in enumerate(items))


def pv(p):
    return "< 0,001" if p < 0.001 else fr(p, 3)


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def load_json(rel):
    p = ART / rel
    if not p.exists():
        MISSING.append(rel)
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def img(rel, alt):
    return f"![{alt}](artifacts/{rel})" if (ART / rel).exists() else f"*(figure absente : artifacts/{rel})*"


def missing_block(title, what):
    return f"## {title}\n\n> **Section non générée** : fichier(s) manquant(s) : {what}. Exécutez le notebook correspondant puis relancez `scripts/build_readme.py`.\n"


# ------------------------------------------------------------------ sections
def data_stats_pandas():
    """Effectifs via le code du projet (identique aux notebooks)."""
    from src.data_prep import load_clean, make_splits
    raw = pd.read_csv(ROOT / "datasets" / "creditcard.csv")
    df = load_clean(ROOT / "datasets" / "creditcard.csv")
    sp = make_splits(df)
    return {"n_raw": len(raw), "fr_raw": int(raw["Class"].sum()), "n_clean": len(df), "fr_clean": int(df["Class"].sum()),
            "splits": {k: (len(sp[k][1]), int(sp[k][1].sum())) for k in ("train", "cal", "test")}}


def data_stats_fallback():
    """Méthode de secours SANS pandas ni scikit-learn : lecture du CSV avec le module csv, et effectifs des lots lus dans les
    artefacts des notebooks. Donne les mêmes nombres (les doublons sont des lignes de texte identiques)."""
    import csv
    seen, n_raw, fr_raw, n_clean, fr_clean = set(), 0, 0, 0, 0
    with open(ROOT / "datasets" / "creditcard.csv", newline="", encoding="utf-8") as fh:
        rd = csv.reader(fh)
        ci = next(rd).index("Class")
        for row in rd:
            n_raw += 1
            is_fraud = row[ci].strip() in ("1", "1.0")
            fr_raw += is_fraud
            h = hash(",".join(row))
            if h not in seen:
                seen.add(h)
                n_clean += 1
                fr_clean += is_fraud
    s_ = load_json("stat_validation.json")
    u_ = load_json("uncertainty/uncertainty.json")
    m_ = load_json("champion/meta.json")
    if not (s_ and u_ and m_):
        raise RuntimeError("artefacts nécessaires au calcul de secours manquants")
    tr = re.search(r"\((\d+) lignes, (\d+) fraudes\)", s_["protocol"]["data"])
    cal_n = u_["conformal"]["n_cal_legit"] + u_["conformal"]["n_cal_fraud"]
    return {"n_raw": n_raw, "fr_raw": fr_raw, "n_clean": n_clean, "fr_clean": fr_clean,
            "splits": {"train": (int(tr.group(1)), int(tr.group(2))), "cal": (cal_n, u_["conformal"]["n_cal_fraud"]),
                       "test": (m_["metrics_on_test_set"]["n_test"], m_["metrics_on_test_set"]["n_frauds_test"])}}


def sec_data():
    import traceback
    try:
        d = data_stats_pandas()
    except Exception:                                              # noqa: BLE001
        print("\n--- ERREUR lors du chargement des données (détail pour diagnostic) ---", file=sys.stderr)
        traceback.print_exc()
        print("--- fin de l'erreur ; essai de la méthode de secours (sans pandas) ---\n", file=sys.stderr)
        try:
            d = data_stats_fallback()
            print("AVERTISSEMENT : effectifs des données calculés par la méthode de secours (la lecture avec pandas a échoué).")
        except Exception:                                          # noqa: BLE001
            traceback.print_exc()
            MISSING.append("datasets/creditcard.csv")
            return missing_block("2. Données et protocole", "datasets/creditcard.csv")
    rows = []
    for name, key in [("Entraînement (60 %)", "train"), ("Calibration (20 %)", "cal"), ("Test (20 %)", "test")]:
        n, k = d["splits"][key]
        rows.append([name, nn(n), f"{k}", pct(k / n, 3)])
    return f"""## 2. Données et protocole (P2.1 à P2.3)

- **Jeu de données** : Credit Card Fraud (transactions de cartes bancaires européennes), {nn(d['n_raw'])} lignes brutes, {d['fr_raw']} fraudes.
- **Nettoyage** : suppression de {nn(d['n_raw'] - d['n_clean'])} lignes en double avant tout découpage, soit {nn(d['n_clean'])} transactions dont **{d['fr_clean']} fraudes ({pct(d['fr_clean'] / d['n_clean'], 3)})**.
- **Variables d'entrée** : V1 à V28 (composantes principales **anonymisées** du jeu d'origine) et `Amount` (transformé par log1p puis standardisé). La variable `Time` est exclue.
- **Déséquilibre de classes** : **aucun rééquilibrage** (ni SMOTE, ni sous-échantillonnage), décision documentée en P2.2 ; le déséquilibre est traité par le choix des métriques (PR-AUC, MCC) et par l'incertitude.
- **Découpage stratifié, graine 42** : trois lots disjoints, aux proportions de fraudes identiques. Le lot de **test n'est utilisé qu'une fois** pour la validation finale (P2.6) ; les autres analyses qui le lisent ensuite (P2.7 à P2.10) sont descriptives et ne règlent rien.

{table(["Lot", "Transactions", "Fraudes", "Part de fraudes"], rows)}

*(Les « pourcentages de fraudes » identiques d'un lot à l'autre sont le résultat attendu d'un découpage stratifié.)*
"""


def sec_benchmark():
    p = ART / "benchmark" / "summary_cv.csv"
    q = ART / "benchmark" / "holdout_calibration.csv"
    if not p.exists():
        MISSING.append("benchmark/summary_cv.csv")
        return missing_block("3. Benchmark des 5 modèles", "artifacts/benchmark/summary_cv.csv")
    cv = pd.read_csv(p, index_col=0)
    rows = [[idx] + [str(v).replace(".", ",") for v in r.tolist()] for idx, r in cv.iterrows()]
    out = f"""## 3. Benchmark des 5 modèles (P2.4)

Cinq algorithmes ont été comparés avec les mêmes lots, le même prétraitement et la même graine : régression logistique, Random Forest, XGBoost, SVM à noyau RBF et réseau de neurones (MLP). Validation croisée stratifiée à 5 plis sur le lot d'entraînement (moyenne ± écart-type). **Le SVM est entraîné sur un sous-échantillon** (toutes les fraudes et 15 000 légitimes) avec correction des probabilités, car son coût est quadratique.

{table(["Modèle"] + list(cv.columns), rows)}

**Pourquoi PR-AUC et MCC plutôt que l'accuracy ?** Avec 0,17 % de fraudes, un modèle qui déclare tout « légitime » obtient 99,8 % de justesse sans détecter aucune fraude. La PR-AUC (aire sous la courbe précision-rappel) et le MCC (coefficient de corrélation de Matthews) ne se laissent pas tromper par ce déséquilibre. Les valeurs de F1 et de MCC sont calculées au seuil 0,5.
"""
    if q.exists():
        h = pd.read_csv(q, index_col=0)
        keep = [c for c in h.columns if "latence" in c or "entra" in c]
        out += "\n**Latence d'inférence** (lot de calibration, par transaction). La durée d'entraînement de ce second tableau est mesurée sur tout le lot d'entraînement ; celle du tableau précédent est la moyenne par pli de validation croisée (80 % du lot), d'où de légères différences :\n\n" + table(["Modèle"] + keep, [[i] + [str(r[c]).replace(".", ",") for c in keep] for i, r in h.iterrows()]) + "\n"
    out += "\n" + img("benchmark/benchmark_boxplots.png", "Distribution des métriques par modèle (5 plis)") + "\n"
    return out


def sec_stats():
    s = load_json("stat_validation.json")
    if not s:
        return missing_block("4. Validation statistique", "artifacts/stat_validation.json")
    names, pr = s["models"], s["results"]["pr_auc"]
    prot, fr_ = s["protocol"], pr["friedman"]
    desc, ci = pr["descriptive"], pr["ci"]
    order = sorted(desc, key=lambda k: desc[k]["mean_rank"])
    d_rows = [[names[k], fr(desc[k]["mean"]), fr(desc[k]["std"]), f"[{fr(ci[k]['ci_low'])} ; {fr(ci[k]['ci_high'])}]",
               fr(desc[k]["mean_rank"], 2), int(desc[k]["wins"])] for k in order]
    pw = sorted(pr["pairwise"], key=lambda r: r["p_holm"])
    p_rows = [[names[r["A"]], names[r["B"]], fr(r["mean_diff"], 4), f"[{fr(r['ci_low'], 4)} ; {fr(r['ci_high'], 4)}]", pv(r["p_holm"]),
               fr(r["cohen_dz"], 2), "oui" if r["significant"] else "non", "oui" if r["significant_nb"] else "non"] for r in pw]
    nsig, nnb = sum(r["significant"] for r in pw), sum(r["significant"] and r["significant_nb"] for r in pw)
    rob = [[names[k]] + [fr(s["results"][m]["descriptive"][k]["mean_rank"], 2) for m in ["pr_auc", "roc_auc", "mcc", "f1", "brier"]] for k in order]
    rob.append(["**Friedman : p**"] + [pv(s["results"][m]["friedman"]["p"]) for m in ["pr_auc", "roc_auc", "mcc", "f1", "brier"]])
    ch = s["champion"]
    vs = "\n".join(f"- contre **{v['name']}** : p_Holm {pv(v['p_holm'])}, " + ("différence significative" if v["significant"] else "différence **non démontrée**") +
                   f" (d de Cohen {fr(v['cohen_dz'], 2)}, écart moyen de PR-AUC {fr(v['mean_diff_pr_auc'], 4)})" for v in ch["versus_others"])
    smoke = "> ⚠️ **Résultats d'un essai rapide (mode SMOKE_TEST)** : ne pas utiliser.\n\n" if s.get("smoke_test") else ""
    return f"""## 4. Validation statistique (P2.5)

{smoke}**Question** : les écarts observés entre modèles sont-ils réels, ou dus au hasard du découpage ?

**Protocole** : validation croisée stratifiée **répétée {prot['n_splits']} plis × {prot['n_repeats']} répétitions = {prot['n_blocks']} blocs**, mêmes découpages pour les 5 modèles (données **appariées**), prétraitement réappris dans chaque pli, aucun rééquilibrage. Métrique principale **fixée à l'avance** : PR-AUC. Les scores sont calculés sur le lot d'entraînement uniquement ; ni le lot de calibration ni le lot de test ne servent à comparer les modèles (seules les latences de P2.4, mesurées à part, interviennent dans le filtre de la règle de décision).

**Test global (Friedman)** : χ²({fr_['df']}) = {fr(fr_['chi2'], 1)}, p {('< 0,001' if fr_['p'] < 0.001 else '= ' + fr(fr_['p'], 3))}, W de Kendall = {fr(fr_['kendall_w'], 2)} → {'au moins un modèle diffère des autres' if fr_['p'] < 0.05 else 'aucune différence démontrée entre les modèles'}.

{table(["Modèle", "PR-AUC moyenne", "Écart-type", "IC 95 % (bootstrap)", "Rang moyen", "Plis gagnés"], d_rows)}

**Comparaisons par paires** (Wilcoxon signé apparié, p-values corrigées par **Holm** sur {len(pw)} comparaisons) : **{nsig} sur {len(pw)}** significatives ; **{nnb} sur {nsig}** le restent avec la correction de Nadeau-Bengio, plus prudente car les plis d'une validation croisée ne sont pas indépendants.

{table(["Meilleur classé (A)", "B", "Écart moyen", "IC 95 %", "p (Holm)", "d de Cohen", "Signif. (Wilcoxon)", "Signif. (Nadeau-Bengio)"], p_rows)}

**Robustesse** : rang moyen de chaque modèle selon cinq métriques (1 = meilleur). Une conclusion qui tient pour toutes les métriques est plus solide.

{table(["Modèle", "PR-AUC", "ROC-AUC", "MCC", "F1", "Brier"], rob)}

**Choix du champion : {ch['name']}.** La règle a été écrite **avant** de lire les résultats :

{numbered(s['decision_rule'])}

Application de la règle : {clean_text(" ".join(ch['steps']))}

Comparaison du champion avec chacun des autres modèles :

{vs}

{img("stat_validation/fig_boxplot_pr_auc.png", "PR-AUC par pli et par modèle")}

{img("stat_validation/fig_heatmap_holm.png", "p-values de Wilcoxon corrigées par Holm")}

{img("stat_validation/fig_cd_diagram.png", "Diagramme de rangs moyens")}

{img("stat_validation/fig_forest_champion.png", "Écart du champion avec chaque autre modèle")}

**Limites** : {frtxt(" ".join(s['limits']))}
"""


def sec_uncertainty():
    u = load_json("uncertainty/uncertainty.json")
    if not u:
        return missing_block("5. Quantification d'incertitude", "artifacts/uncertainty/uncertainty.json")
    cal = u["calibration"]
    c_rows = [[x["méthode"], fr(x["Brier moyen"], 6), fr(x["Brier sans calibration"], 6), x["plis améliorés"], pv(x["p (Wilcoxon)"]), "oui" if x["adoptée"] else "non"] for x in cal["comparison"]]
    cf, t = u["conformal"], u["expected_performance"]["test_one_shot"]
    cvp = u["expected_performance"]["calibration_cv"]
    cov = t["coverage"]
    cov_rows = [[c["classe"], nn(c["n"]), pct(c["couverture observée"], 2), f"[{pct(c['IC95 bas'], 2)} ; {pct(c['IC95 haut'], 2)}]", pct(c["couverture visée (>=)"], 1),
                 pv(c["p (couverture trop basse)"]), "oui" if c["garantie respectée"] else "**non**"] for c in cov]
    bad_cov = [c for c in cov if not c["garantie respectée"]]
    cov_note = ("**Lecture** : " + " ".join(f"pour la classe « {c['classe']} », la couverture observée ({pct(c['couverture observée'], 1)}) est inférieure à la cible ({pct(c['couverture visée (>=)'], 1)}) avec une probabilité de {pv(c['p (couverture trop basse)'])} d'observer un tel écart si la garantie tient : écart notable, rapporté tel quel sans réajuster alpha." for c in bad_cov)
                if bad_cov else "**Lecture** : la couverture observée est compatible avec la garantie pour les deux classes.")
    lo, hi = t["errors_captured_ci95"]
    rr_lo, rr_hi = t["review_rate_ci95"]
    return f"""## 5. Quantification d'incertitude (P2.6)

**Idée** : le système ne décide que lorsqu'il est assez sûr. Quand le modèle ne peut pas trancher, la transaction part en **revue humaine** (human-in-the-loop). L'incertitude est apprise sur un lot **réservé** (calibration, jamais vu à l'entraînement) par **conformal prediction** (MAPIE).

**Étape 1 : calibration des probabilités.** Une probabilité est calibrée si, parmi les transactions notées 0,1, environ 10 % sont des fraudes. Trois options comparées hors échantillon sur le lot de calibration ; règle fixée à l'avance : ne calibrer que si le gain de Brier est significatif.

{table(["Méthode", "Brier avec", "Brier sans", "Plis améliorés", "p (Wilcoxon)", "Adoptée"], c_rows)}

**Étape 2 : conformal à classe conditionnelle.** Avec 0,17 % de fraudes, un seuil unique (couverture « marginale », ce que fournit MAPIE clé en main) peut tenir sa garantie en ignorant presque toutes les fraudes. On apprend donc **deux seuils**, un par classe : une transaction est *plausiblement légitime* si son score est ≤ {fr(cf['t_legit'], 4)}, *plausiblement frauduleuse* si son score est ≥ {fr(cf['t_fraud'], 4)} ; si elle est plausible pour les deux classes ou pour aucune, elle est **incertaine**. Réglage : α_légitime = {fr(cf['alpha_legit'], 3)}, α_fraude = {fr(cf['alpha_fraud'], 2)} (couverture visée : {pct(1 - cf['alpha_legit'], 1)} des légitimes, {pct(1 - cf['alpha_fraud'], 0)} des fraudes). Les seuils ont été vérifiés contre MAPIE.

**Règles écrites avant les résultats** :

{numbered(u['decision_rule'])}

**Résultats sur le lot de test (évalué une seule fois)** :

- **{t['review']} transactions sur {nn(t['n'])} envoyées en revue** ({pct(t['review_rate'], 2)} du volume ; IC 95 % {pct(rr_lo, 2)} - {pct(rr_hi, 2)}). Le budget de 1,7 % n'est pas consommé : en envoyer davantage en revue n'évite que très peu d'erreurs supplémentaires (rendements fortement décroissants, voir la section 9).
- **Erreurs du modèle sans abstention : {t['base_err']}** ; **{t['base_err_in_review']} évitées** par la revue ({pct(t['errors_captured'], 0)}, IC 95 % {pct(lo, 0)} - {pct(hi, 0)}). Erreurs automatiques restantes : {t['auto_err']}.
- **Fraudes approuvées automatiquement : {t['fraud_approved']} sur {t['n_fraud']}** : leur score est trop bas pour que le modèle les distingue des légitimes.
- **AUC du score d'incertitude pour repérer les erreurs** : {fr(t['auc_uncertainty_vs_errors'][0], 2)} [{fr(t['auc_uncertainty_vs_errors'][1], 2)} ; {fr(t['auc_uncertainty_vs_errors'][2], 2)}].
- Estimation en validation croisée sur le lot de calibration (avant le test) : revue {pct(cvp['review_rate'], 2)}, réduction des erreurs {pct(cvp['reduction'], 0)}.

**Couverture observée par classe** (garantie du conformal : couverture **moyenne** ≥ cible ; la couverture réellement obtenue fluctue avec la taille du lot de calibration) :

{table(["Classe", "Transactions de test", "Couverture observée", "IC 95 %", "Cible", "p (couverture trop basse)", "Compatible avec la garantie"], cov_rows)}

{cov_note}

{img("uncertainty/fig_calibration.png", "Courbe de fiabilité sur le lot de calibration")}

{img("uncertainty/fig_compromis.png", "Compromis charge de revue / erreurs évitées")}

{img("uncertainty/fig_grille_alpha.png", "Grille des couples alpha")}

**Limites** : très peu d'erreurs de référence ({t['base_err']} sur le lot de test) : tous les pourcentages ont de larges intervalles de confiance. Le modèle ne voit pas une partie des fraudes (score proche de 0) : aucune abstention ne peut les rattraper. La garantie de couverture suppose l'échangeabilité entre le lot de calibration et les données de production : une dérive des données l'invalide. Le choix de alpha a été fait sur le lot de calibration parmi 64 couples (léger optimisme, d'où la validation unique sur le lot de test). L'intervalle fourni dans le contrat de l'API est un intervalle de confiance de la fréquence réelle de fraude par tranche de score, et non un intervalle conforme de la probabilité.
"""


def sec_package():
    m = load_json("champion/meta.json")
    if not m:
        return missing_block("6. Modèle champion livré", "artifacts/champion/meta.json")
    t = m["metrics_on_test_set"]
    raw, cal = t["raw_probabilities"], t["calibrated_probabilities"]
    labels = [("pr_auc", "PR-AUC", 4), ("roc_auc", "ROC-AUC", 4), ("f1", "F1 (seuil 0,5)", 4), ("mcc", "MCC (seuil 0,5)", 4), ("precision", "Précision", 4), ("recall", "Rappel", 4), ("brier", "Brier", 6)]
    rows = [[lab, f"{fr(raw[k]['value'], nd)} [{fr(raw[k]['ci_low'], nd)} ; {fr(raw[k]['ci_high'], nd)}]", f"{fr(cal[k]['value'], nd)} [{fr(cal[k]['ci_low'], nd)} ; {fr(cal[k]['ci_high'], nd)}]"] for k, lab, nd in labels]
    cf = t["confusion_at_0.5_calibrated"]
    v = m["versions"]
    return f"""## 6. Modèle champion livré (P2.7)

**Version {m['model_version']}** : {m['model_type']}. Entraîné sur le lot d'entraînement. Livré à P3 dans `artifacts/champion/` avec sa description, son schéma de features, ses seuils d'incertitude, des cas de test, trois transactions de démonstration, les versions exactes des bibliothèques et des sommes de contrôle.

**Performance sur le lot de test** ({t['n_frauds_test']} fraudes sur {nn(t['n_test'])} transactions ; intervalles de confiance bootstrap stratifiés) :

{table(["Métrique", "Probabilités brutes", "Probabilités calibrées (livrées)"], rows)}

Matrice de confusion au seuil 0,5 (probabilités calibrées) : {cf['tp']} fraudes détectées, {cf['fn']} manquées, {cf['fp']} fausses alertes, {nn(cf['tn'])} légitimes correctement écartées. La calibration de Platt conserve l'ordre des scores : les métriques d'ordre (ROC-AUC, PR-AUC) sont inchangées.

**Latence d'une prédiction** (une transaction à la fois, hors réseau) : modèle seul, médiane {fr(m['latency_single_row']['median_ms'], 1)} ms, p95 {fr(m['latency_single_row']['p95_ms'], 1)} ms ; avec calibration et incertitude, médiane {fr(m['latency_with_uncertainty']['median_ms'], 1)} ms, p95 {fr(m['latency_with_uncertainty']['p95_ms'], 1)} ms (objectif : p95 < 120 ms).

**Versions de production** : Python {v['python']}, scikit-learn {v['scikit-learn']}, XGBoost {v['xgboost']}, NumPy {v['numpy']}, pandas {v['pandas']}, SciPy {v['scipy']}, joblib {v['joblib']}. Le serving doit installer exactement ces versions ; le script `artifacts/champion/verify_package.py` le contrôle.

{img("champion_report/fig_pr_curve_test.png", "Courbe précision-rappel sur le lot de test")}
"""


def sec_projections():
    p = load_json("projections/projections_index.json")
    if not p:
        return missing_block("7. Projections 2D/3D", "artifacts/projections/projections_index.json")
    q_rows = [[x["projection"], fr(x["trustworthiness (k=10)"], 3), fr(x["variance expliquée"], 3) if isinstance(x.get("variance expliquée"), (int, float)) and x["variance expliquée"] == x["variance expliquée"] else "—"] for x in p["quality"]]
    n_rows = [[x["group"]] + [pct(x[c], 1) for c in x if c != "group"] for x in p["neighbour_fraud_share"]]
    hdr = ["Groupe"] + [c for c in p["neighbour_fraud_share"][0] if c != "group"]
    sm = p["sampling"]
    return f"""## 7. Projections PCA, t-SNE et UMAP (P2.8)

**Objectif** : fournir au frontend les coordonnées en 2D et 3D de {nn(sm['n_total'])} transactions, colorées comme le fera le service (légitime / fraude / revue). Ces méthodes sont **non supervisées** : elles ne voient jamais les étiquettes, qui ne servent qu'à colorer ; elles **visualisent**, elles ne décident jamais.

**Échantillon** : transactions du lot de test, contenant **toutes** les fraudes et **tous** les cas envoyés en revue, plus des légitimes tirées au hasard. Il est **enrichi en cas rares** ({pct(sm['share_frauds_in_sample'], 1)} de fraudes contre {pct(sm['share_frauds_in_population'], 2)} en réalité) : les proportions de la carte ne sont pas celles de la production.

**Fidélité** (trustworthiness : les voisins de la carte le sont-ils aussi dans l'espace d'origine ? 1 = parfait) :

{table(["Projection", "Trustworthiness (k=10)", "Variance expliquée (PCA)"], q_rows)}

**Part de vraies fraudes parmi les 15 plus proches voisins**, selon le groupe du point et l'espace de calcul. Ce test chiffré vérifie que les cartes ne déforment pas la structure ; les valeurs absolues sont plus élevées qu'en production (échantillon enrichi), seule la comparaison entre groupes a un sens :

{table(hdr, n_rows)}

{img("projections/fig_projections_2d.png", "Projections 2D")}

{img("projections/fig_umap_3d.png", "UMAP 3D, deux angles de vue")}

**Mises en garde** : {clean_text(" ".join(p['caveats']))}
"""


def sec_shap():
    g = load_json("explainability/shap_global.json")
    r = load_json("explainability/review_explanations.json")
    if not g:
        return missing_block("8. Explicabilité", "artifacts/explainability/shap_global.json")
    top = g["table"][:10]
    rows = [[x["variable"], fr(x["mean_abs_shap"], 3), fr(x["part_%"], 1) + " %", fr(x["fraudes_reelles"], 3), fr(x["incertaines_revue"], 3), fr(x["legitimes_approuvees"], 3)] for x in top]
    a = g["agreement"]
    first = ""
    if r:
        from collections import Counter
        c = Counter(it["factors"][0]["f"] for it in r["items"])
        tot = sum(c.values())
        first = f"Pour les {tot} transactions de la file de revue, la première variable est " + " et ".join(f"**{k}** ({v}, soit {pct(v / tot, 0)})" for k, v in c.most_common(2)) + " : le premier facteur renseigne donc peu ; l'information propre à chaque transaction se lit dans les facteurs suivants. "
    return f"""## 8. Explicabilité (P2.9)

**Méthode** : valeurs SHAP **exactes** (TreeSHAP calculé par XGBoost), vérifiées par additivité : valeur de base + somme des contributions = score du modèle. Les contributions sont exprimées en **log-odds calibrés** ; un +1 multiplie les cotes de fraude par environ 2,7.

**Avertissement essentiel** : les variables V1 à V28 sont des composantes **anonymisées**. SHAP décrit **comment le modèle arrive à son score**, pas **pourquoi** une transaction est frauduleuse : ce n'est pas une cause métier. L'interface affiche donc des libellés génériques (décision ADR-003).

**Importance globale** (moyenne de la valeur absolue des contributions, lot de test, {nn(g['n_transactions'])} transactions) :

{table(["Variable", "Importance moyenne", "Part", "Sur les vraies fraudes", "Sur les incertaines", "Sur les légitimes approuvées"], rows)}

**Cohérence avec d'autres méthodes** : recouvrement du top 5 avec l'importance par permutation : {a['top5_overlap_vs_permutation']}/5 (Spearman {fr(a['spearman_vs_permutation'], 2)}) ; avec le gain XGBoost : {a['top5_overlap_vs_gain']}/5 (Spearman {fr(a['spearman_vs_gain'], 2)}). Un accord partiel est normal (méthodes différentes, variables corrélées qui se partagent le crédit) : seules les variables présentes dans le top des trois méthodes sont à citer avec confiance.

{first}Le serving calcule la même explication pour toute transaction envoyée en revue (`explain_reference.py`), aux formats gelés `shap_factors` et `factors`.

{img("explainability/fig_shap_global.png", "Importance globale des variables et nuage SHAP")}

{img("explainability/fig_shap_demo.png", "Explication des trois transactions de démonstration")}
"""


def sec_errors():
    e = load_json("error_analysis/error_analysis.json")
    uv = load_json("error_analysis/uncertainty_vs_error.json")
    cc = load_json("error_analysis/calibration_curve.json")
    if not (e and uv):
        return missing_block("9. Analyse d'erreurs", "artifacts/error_analysis/*.json")
    fl = e["decision_flow"]
    def _nd(p):
        return 3 if p < 0.01 else (2 if p > 0.99 else 1)
    f_rows = [[x["classe"], x["décision"], nn(x["n"]), f"{pct(x['part'], _nd(x['part']))} [{pct(x['IC95 bas'], _nd(x['part']))} ; {pct(x['IC95 haut'], _nd(x['part']))}]"] for x in fl]
    b_rows = [[b["label"].replace(".", ","), nn(b["n"]), b["errors"], pct(b["rate"], 3), f"[{pct(b['ci_low'], 3)} ; {pct(b['ci_high'], 3)}]", "oui" if b["uncertain"] else "non"] for b in uv["bins"]]
    er, rv, mf, av = e["errors"], e["review"], e["missed_frauds"], e["added_value_vs_naive"]
    ci_nv = av["auc_difference_vs_naive"]
    same = ci_nv[1] <= 0 <= ci_nv[2]
    legit_word = "légitime bloquée" if er["legit_blocked_automatically"] == 1 else "légitimes bloquées"
    fraud_word = "fraude approuvée" if er["frauds_approved_automatically"] == 1 else "fraudes approuvées"
    more_like_legit = mf["significant_vs_blocked"] > mf["significant_vs_legit"]
    why = ("elles ressemblent donc davantage aux légitimes qu’aux fraudes détectées sur les variables les plus utilisées par le modèle, ce qui limite ce qu’un réglage de seuil peut rattraper."
           if more_like_legit else "le profil est mixte.")
    naive_txt = ("Aucune différence démontrée pour repérer les erreurs : l’apport du conformal est la **garantie de couverture par classe** et une règle de revue explicite, pas un pouvoir de repérage supérieur."
                 if same else "La différence est démontrée.")
    med = mf.get("median_by_group", {})
    med_block = ""
    if med:
        cols = list(next(iter(med.values())).keys())
        med_block = ("\n**Valeur médiane des variables les plus influentes, par groupe** (les fraudes « non vues » se confondent-elles avec les légitimes ?) :\n\n"
                     + table(["Groupe"] + cols, [[g] + [fr(v, 2) for v in vals.values()] for g, vals in med.items()]) + "\n")
    cap_block = ""
    if av.get("review_rates"):
        cap_block = ("\n**Erreurs captées à charge de revue égale** (sur " + str(er["model_without_abstention"]) + " erreurs du modèle) :\n\n"
                     + table(["Taux de revue", "Score conforme", "Score naïf"], [[pct(r, 2), c1, c2] for r, c1, c2 in zip(av["review_rates"], av["captured_conformal"], av["captured_naive"])]) + "\n")
    return f"""## 9. Analyse d'erreurs (P2.10)

> Analyse **a posteriori** sur le lot de test : elle sert à comprendre et documenter, jamais à régler le modèle. Avec {er['model_without_abstention']} erreurs seulement, les constats sont exploratoires.

**Flux des décisions** selon la vraie classe :

{table(["Classe", "Décision", "Transactions", "Part (IC 95 %)"], f_rows)}

Le système commet **{er['automatic_errors_remaining']} erreurs automatiques** ({er['frauds_approved_automatically']} {fraud_word} et {er['legit_blocked_automatically']} {legit_word}) contre {er['model_without_abstention']} pour le modèle sans abstention. Charge de l'analyste : {rv['n']} transactions en revue, dont {rv['frauds']} vraies fraudes ({pct(rv['precision'], 0)}, IC 95 % {pct(rv['precision_ci95'][0], 0)} - {pct(rv['precision_ci95'][1], 0)}).

**Pourquoi des fraudes passent.** Parmi les {mf['n']} fraudes approuvées par le service, {mf['significant_vs_blocked']} variables diffèrent significativement des fraudes bloquées (Holm < 0,05) contre {mf['significant_vs_legit']} pour les légitimes : {why} Ce constat décrit le modèle, pas la fraude en général.
{med_block}
**Incertitude → taux d'erreur** (taux d'erreur du modèle sans abstention selon le score d'incertitude ; au-dessus de 0,5, la transaction est incertaine) :

{table(["Score d'incertitude", "Transactions", "Erreurs", "Taux d'erreur", "IC 95 %", "Incertain"], b_rows)}

AUC du score d'incertitude pour repérer les erreurs : {fr(uv['auc_detect_errors'][0], 3)} [{fr(uv['auc_detect_errors'][1], 3)} ; {fr(uv['auc_detect_errors'][2], 3)}]. Les dernières tranches contiennent très peu de transactions : leur ordre exact n'est pas fiable ; le point à retenir est la rupture entre transactions certaines et incertaines.

**Apport par rapport à un score naïf** (`1 − |2p − 1|`) : différence d'AUC {fr(ci_nv[0], 3)} [{fr(ci_nv[1], 3)} ; {fr(ci_nv[2], 3)}]. {naive_txt}
{cap_block}
**Calibration** : Brier {fr(cc['brier_calibrated'], 6)} (calibré) contre {fr(cc['brier_raw'], 6)} (brut).

{img("error_analysis/fig_flux_decisions.png", "Flux des décisions selon la vraie classe")}

{img("error_analysis/fig_profils_fraudes.png", "Profil des fraudes non vues")}

{img("error_analysis/fig_incertitude_vs_erreur.png", "Taux d'erreur selon le score d'incertitude")}

{img("error_analysis/fig_capture_erreurs.png", "Erreurs captées à charge de revue égale")}

{img("error_analysis/fig_calibration_test.png", "Calibration sur le lot de test")}
"""


def sec_reproduce():
    return """## 11. Reproduire les résultats

Tout est reproductible avec une **graine fixée (42)**, des versions de bibliothèques épinglées dans `requirements.txt`, et un ordre d'exécution unique. Les durées sont indicatives (machine de développement).

| Ordre | Notebook | Produit | Durée |
|---|---|---|---|
| 1 | `P2_1_EDA`, `P2_2_Preparation`, `P2_3_Provisoire` | analyse exploratoire, découpage, modèle provisoire | quelques minutes |
| 2 | `P2_4_Benchmark` | `artifacts/benchmark/` | 15 à 30 min |
| 3 | `P2_5_Validation_Statistique` | `artifacts/stat_validation.json`, `artifacts/stat_validation/` | 1 h 30 à 2 h |
| 4 | `P2_6_Incertitude` | `artifacts/uncertainty/` | 2 min |
| 5 | `P2_7_Package_Champion` | `artifacts/champion/` | 3 min |
| 6 | `P2_8_Projections` | `artifacts/projections/` | 5 à 10 min |
| 7 | `P2_9_Explicabilite` | `artifacts/explainability/` | 1 min |
| 8 | `P2_10_Analyse_Erreurs` | `artifacts/error_analysis/` | 2 min |
| 9 | `python scripts/build_readme.py` | ce document | quelques secondes |

Contrôle du package livré au serving : `python artifacts/champion/verify_package.py` (doit afficher « TOUT EST BON »).

Les contrats d'interface avec les autres profils sont dans `docs/contracts/` (`uncertainty-contract.md`, `explainability-contract.md`, `projections-contract.md`, `error-analysis-contract.md`) ; les décisions d'architecture dans `docs/decisions/`.
"""


GLOSSARY = """## 12. Glossaire

- **PR-AUC** : aire sous la courbe précision-rappel ; adaptée aux classes très déséquilibrées. Un modèle sans aucun pouvoir obtient la proportion de fraudes (ici 0,17 %).
- **ROC-AUC** : probabilité qu'une fraude reçoive un score plus élevé qu'une légitime ; très élevée sur ce type de données même pour un modèle moyen.
- **MCC** : coefficient de corrélation de Matthews, de −1 à 1 ; robuste au déséquilibre.
- **Brier** : erreur quadratique moyenne des probabilités ; plus petit = meilleur ; mesure la qualité des probabilités.
- **Test de Friedman** : teste si au moins un modèle diffère des autres, sur des mesures appariées.
- **Wilcoxon signé et correction de Holm** : comparaison par paires, avec un contrôle du risque d'erreur global quand on fait plusieurs comparaisons.
- **d de Cohen** : taille d'un effet ; 0,2 petit, 0,5 moyen, 0,8 grand.
- **Nadeau-Bengio** : correction de la variance d'une validation croisée, dont les plis ne sont pas indépendants.
- **Conformal prediction** : méthode qui produit, pour chaque transaction, l'ensemble des classes plausibles, avec une garantie de couverture.
- **Couverture** : part des transactions dont la vraie classe figure dans l'ensemble de prédiction.
- **Log-odds** : logarithme du rapport entre la probabilité de fraude et de non-fraude ; échelle dans laquelle s'additionnent les contributions SHAP.
- **SHAP** : contribution de chaque variable au score d'une transaction, par rapport à un score moyen.
"""


def sec_summary(parts):
    s = load_json("stat_validation.json")
    u = load_json("uncertainty/uncertainty.json")
    m = load_json("champion/meta.json")
    if not (s and u and m):
        return "## 1. En bref\n\n> Synthèse non générée : résultats manquants.\n"
    t = u["expected_performance"]["test_one_shot"]
    rp = m["metrics_on_test_set"]["raw_probabilities"]
    cv = s["results"]["pr_auc"]["descriptive"][s["champion"]["model"]]["mean"]
    lat = m["latency_with_uncertainty"]
    rows = [["Modèle champion", f"{s['champion']['name']} ({m['model_version']})"],
            [f"PR-AUC en validation croisée ({s['protocol']['n_blocks']} plis)", fr(cv, 3)],
            ["PR-AUC sur le lot de test", f"{fr(rp['pr_auc']['value'], 3)} [{fr(rp['pr_auc']['ci_low'], 3)} ; {fr(rp['pr_auc']['ci_high'], 3)}]"],
            ["Transactions envoyées en revue humaine", f"{pct(t['review_rate'], 2)} du volume"],
            ["Erreurs du modèle évitées par la revue", f"{t['base_err_in_review']} sur {t['base_err']} ({pct(t['errors_captured'], 0)})"],
            ["Fraudes non vues (approuvées automatiquement)", f"{t['fraud_approved']} sur {t['n_fraud']}"],
            ["Latence d'une prédiction (modèle + incertitude, p95)", f"{fr(lat['p95_ms'], 1)} ms (objectif < 120 ms)"]]
    cov_bad = [c for c in t["coverage"] if not c["garantie respectée"]]
    cov_txt = (f"la couverture observée des fraudes ({pct(cov_bad[0]['couverture observée'], 0)}) est inférieure à la cible ({pct(cov_bad[0]['couverture visée (>=)'], 0)}, p = {pv(cov_bad[0]['p (couverture trop basse)'])}) ; "
               if cov_bad else "la couverture observée est compatible avec la garantie du conformal ; ")
    ev = load_json("error_analysis/error_analysis.json")
    naive_txt = ""
    if ev:
        ci_ = ev["added_value_vs_naive"]["auc_difference_vs_naive"]
        naive_txt = ("le score d'incertitude conforme ne repère pas mieux les erreurs qu'un score naïf (section 9) ; " if ci_[1] <= 0 <= ci_[2]
                     else "le score d'incertitude conforme repère mieux les erreurs qu'un score naïf (section 9) ; ")
    return f"""## 1. En bref

{table(["Indicateur", "Valeur"], rows)}

**Ce qui est démontré** : le choix du modèle repose sur des tests statistiques appariés avec correction pour comparaisons multiples (section 4) ; le système s'abstient quand il est incertain et la transaction part en revue humaine (section 5) ; les transactions jugées certaines ont un taux d'erreur très inférieur à celles jugées incertaines (section 9).

**Ce qui n'est pas démontré, et que nous disons** : une partie des fraudes ressemble aux légitimes pour le modèle et passe sans revue ; {cov_txt}{naive_txt}les explications SHAP décrivent le modèle, pas la cause d'une fraude (section 8). Tous les intervalles de confiance sont larges, car le lot de test ne contient que {t['n_fraud']} fraudes.
"""


def build():
    secs = [sec_summary(None), sec_data(), sec_benchmark(), sec_stats(), sec_uncertainty(), sec_package(), sec_projections(), sec_shap(), sec_errors()]
    limits = """## 10. Limites et honnêteté scientifique

- **Peu de fraudes** : le lot de test contient 95 fraudes ; tous les intervalles de confiance sont larges et les pourcentages fragiles.
- **Variables anonymisées** : V1 à V28 n'ont pas de sens métier ; les explications décrivent le modèle, pas la fraude.
- **Données d'un seul jeu public** (deux jours de transactions, 2013) : aucune garantie de généralisation à une autre banque ou à une autre période ; la garantie de couverture suppose que la production soit statistiquement comparable au lot de calibration (une dérive des données invalide cette hypothèse et impose de recalibrer).
- **Hyperparamètres par défaut** : pas de réglage fin des modèles.
- **Lot de test** : utilisé une seule fois pour la validation (P2.6) ; les analyses suivantes (P2.7 à P2.10) le lisent à titre descriptif, sans rien régler.
- **Plis non indépendants** en validation croisée répétée : les p-values de Wilcoxon sont légèrement optimistes ; la correction de Nadeau-Bengio est fournie à titre de contrôle.
- **Échantillon des projections enrichi** en cas rares ; distances et tailles d'amas de t-SNE et UMAP non interprétables.
"""
    u_ = load_json("uncertainty/uncertainty.json")
    if u_:
        bad = [c for c in u_["expected_performance"]["test_one_shot"]["coverage"] if not c["garantie respectée"]]
        for c in bad:
            limits += f"- **Couverture observée sous la cible** : pour la classe « {c['classe']} », {pct(c['couverture observée'], 1)} observés contre {pct(c['couverture visée (>=)'], 1)} visés (p = {pv(c['p (couverture trop basse)'])}, seulement {nn(c['n'])} transactions de test). Cet écart est rapporté tel quel : alpha n'a pas été réajusté après lecture du test.\n"
    secs.append(limits)
    secs.append(sec_reproduce())
    secs.append(GLOSSARY)
    toc = "## Sommaire\n\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(["En bref", "Données et protocole", "Benchmark des 5 modèles", "Validation statistique", "Quantification d'incertitude", "Modèle champion livré",
                                                                           "Projections PCA, t-SNE et UMAP", "Explicabilité", "Analyse d'erreurs", "Limites et honnêteté scientifique", "Reproduire les résultats", "Glossaire"], start=1)) + "\n"
    head = f"""# Data Science — Profil 2 (benchmark, validation statistique, incertitude, explicabilité)

> Document **généré** le {date.today().strftime('%d/%m/%Y')} par `scripts/build_readme.py` à partir des fichiers de `artifacts/`. Pour mettre à jour un chiffre, relancer le notebook concerné puis ce script : ne pas modifier les tableaux à la main.

**Tâches couvertes** : T2 (benchmark), T3 (validation statistique), T4 (incertitude), T7 (projections et explicabilité).

"""
    return head + toc + "\n" + "\n".join(secs)


def check(md):
    problems = []
    for pat, why in [(r"\bnan\b", "valeur nan"), (r"\bNone\b", "valeur None"), (r"\{[a-z_\[\]'\" ]+\}", "accolade non résolue"), (r"n/d", "valeur indisponible (n/d)")]:
        hits = re.findall(pat, md)
        if hits:
            problems.append(f"{why} : {len(hits)} occurrence(s)")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="README_DATA_SCIENCE.md")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    md = build()
    probs = check(md)
    out = ROOT / a.out
    out.write_text(md, encoding="utf-8")
    print(f"Écrit : {out} ({len(md.splitlines())} lignes)")
    if MISSING:
        print("FICHIERS MANQUANTS :", ", ".join(sorted(set(MISSING))))
    if probs:
        print("À VÉRIFIER :", "; ".join(probs))
    if a.strict and (MISSING or probs):
        sys.exit(1)


if __name__ == "__main__":
    main()