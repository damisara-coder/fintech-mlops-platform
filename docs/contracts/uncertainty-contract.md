# Contrat « incertitude » (P2.6) — pour P1, P3, P4 et P2.7

Produit par le Profil 2 (`ml-research/notebooks/P2_6_Incertitude.ipynb`). Toute modification passe par une PR validée par P2 et P3.

## 1. Ce qui est livré

| Fichier (dans `ml-research/artifacts/uncertainty/`) | Pour qui | Contenu |
|---|---|---|
| `uncertainty.json` | P3, P4 | seuils, calibrateur, intervalles, performances attendues, limites. Clé `params` = tout ce dont le serving a besoin |
| `golden_cases.json` | P3 | cas de test (entrée → sortie attendue) pour vérifier le portage |
| `champion_model.joblib` | P3 (via P2.7) | le modèle champion entraîné. **Les seuils dépendent de ses scores : ne jamais le remplacer sans refaire P2.6** |
| `../../src/uncertainty_serving_reference.py` | P3 | code de référence en Python pur (zéro dépendance), à copier tel quel |

## 2. Correspondance avec `predict-contract.json`

| Champ de la réponse `/predict` | Définition |
|---|---|
| `probability` | score de fraude calibré (méthode Platt, étape `calibrate`) |
| `prediction` | `1` si `probability >= 0.5`, sinon `0` |
| `is_uncertain` | `(s <= t_legit) == (s >= t_fraud)` : l'ensemble de prédiction conforme n'a pas exactement une classe |
| `uncertainty_score` | dans [0, 1] ; **`> 0.5` si et seulement si `is_uncertain`** ; maximal au milieu de la zone d'indécision (log-odds) |
| `interval` | IC 95 % (Wilson) de la fréquence réelle de fraude parmi les transactions de score comparable du lot de calibration, étendu pour contenir `probability` |

La règle de décision du risk-service de P1 est **conservée** : incertain → `HUMAN_REVIEW` ; sinon `p >= 0.90` → `BLOCKED` ; `p <= 0.50` → `APPROVED` ; sinon `HUMAN_REVIEW`. Le champ `is_uncertain` existait déjà dans le contrat. La comparaison effectuée dans le notebook (section 9) donne **16 erreurs automatiques avec la variante « ensemble conforme » et 16 avec la règle de P1**, pour un taux de revue de 0,22 % dans les deux cas. La règle de P1 est donc conservée sans modification.

## 3. Branchement côté serving (P3)

1. Copier `uncertainty_serving_reference.py` dans `mlops-serving/app/uncertainty.py`.
2. Au démarrage : `params = json.load(open("uncertainty.json"))["params"]` (une seule fois, comme le modèle).
3. À chaque requête : `p_raw = model.predict_proba(X)[0, 1]` puis `out = apply(p_raw, params)` ; remplacer le calcul provisoire `1 - |2p - 1|`.
4. Ajouter `xgboost` aux dépendances du serving, **aux mêmes versions que `ml-research`** (scikit-learn, xgboost, numpy, pandas) : un modèle sérialisé avec d'autres versions peut échouer au chargement.
5. Test PyTest (obligatoire, requis par la CI de P5) :

```python
import json, pathlib, pytest
from app.uncertainty import apply

ART = pathlib.Path("ml-research/artifacts/uncertainty")
PARAMS = json.loads((ART / "uncertainty.json").read_text(encoding="utf-8"))["params"]
CASES = json.loads((ART / "golden_cases.json").read_text(encoding="utf-8"))["cases"]

@pytest.mark.parametrize("case", CASES)
def test_golden(case):
    out, exp = apply(case["input_probability"], PARAMS), case["expected"]
    assert out["is_uncertain"] == exp["is_uncertain"]
    assert out["decision"] == exp["decision"]
    assert out["prediction"] == exp["prediction"]
    for k in ("probability", "uncertainty_score"):
        assert out[k] == pytest.approx(exp[k], abs=1e-9)
    assert out["interval"] == pytest.approx(exp["interval"], abs=1e-9)
```

## 4. Pour P4 (écran ML Analytics et file de revue)

- Remplacer les chiffres fictifs de la maquette 4 par `uncertainty.json` → `expected_performance` (taux de revue, erreurs évitées, couverture) et `calibration`.
- **Afficher les valeurs mesurées de `uncertainty.json`, jamais les cibles** (1,7 % de revue, 75 % de couverture des fraudes).
- Le graphique « taux d'erreur selon l'incertitude » est produit en `fig_erreur_vs_incertitude.png` ; les valeurs sont dans le notebook, section 9.
- File de revue : trier par `uncertainty_score` décroissant (seules les transactions `is_uncertain` ou en zone grise y arrivent).
- Afficher l'`interval` comme « fréquence réelle de fraude parmi les transactions de score comparable », **pas** comme un intervalle de confiance sur le score.

## 5. Pour P2.7 (modèle champion et package)

Livrer à P3 **le modèle de `champion_model.joblib`**, accompagné de `uncertainty.json`. Ne pas réentraîner : si le modèle change, P2.6 doit être refait (les seuils sont liés à ses scores).

## 6. Garanties et limites (à ne pas sur-promettre)

- **Garanti en théorie** (si les données de production sont échangeables avec le lot de calibration) : la couverture **moyenne** est d'au moins `1 - alpha_legit` pour les légitimes et `1 - alpha_fraud` pour les fraudes. La couverture réellement obtenue fluctue avec la taille du lot de calibration (94 fraudes seulement).
- **Observé sur le lot de test** : légitimes 99,82 % (cible 99,8 %), fraudes **63 %** (IC 95 % 53–73 %) pour une cible de 75 %, soit p = 0,032 : un écart notable. alpha n'a pas été réajusté après lecture du test. **Ne pas annoncer « 75 % des fraudes couvertes » : annoncer « 75 % visés, 63 % observés ».**
- **Mesuré, non garanti** : taux de revue, erreurs évitées. Très peu d'erreurs de référence (29 sur le lot de test) : intervalles de confiance larges.
- Une partie des fraudes reçoit un score proche de 0 : le modèle ne les voit pas, et aucune abstention ne peut les rattraper.
- L'`interval` est large pour les scores élevés, car peu de transactions de calibration y figurent : il reflète un manque de données, pas une imprécision du modèle.
- En cas de dérive des données (risque R6), la couverture n'est plus garantie : il faut recalibrer (refaire P2.6 sur des données récentes).

## 7. Résultats mesurés (lot de test, évalué une seule fois)

| Mesure | Valeur |
|---|---|
| Réglage | alpha_légitime = 0,002 ; alpha_fraude = 0,25 ; calibration Platt |
| Seuils (espace calibré) | `t_legit` = **0.012617879008118478** ; `t_fraud` = **0.8684112214815064** |
| Transactions envoyées en revue | 0,22 % du volume (123 sur 56 746) |
| Erreurs du modèle évitées | 13 sur 29 (45 %, IC 95 % 26–64 %) |
| Fraudes approuvées automatiquement | 15 sur 95 (score trop bas : invisibles au modèle) |
| Couverture des légitimes | 99,82 % (cible 99,8 %) |
| Couverture des fraudes | 63 % (IC 95 % 53–73 %) pour une cible de 75 %, p = 0,032 |
| AUC du score d'incertitude (repérer les erreurs) | 0,90 (IC 0,82–0,96) |
