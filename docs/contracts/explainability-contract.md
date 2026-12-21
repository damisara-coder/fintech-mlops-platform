# Contrat « explicabilité » (P2.9) — pour P1, P3 et P4 (file de revue et simulateur)

Produit par le Profil 2 (`ml-research/notebooks/P2_9_Explicabilite.ipynb`). Toute modification passe par une PR validée par P2 et P3.

## 1. Ce qui est livré (`ml-research/artifacts/explainability/`)

| Fichier | Pour qui | Contenu |
|---|---|---|
| `review_explanations.json` | P4, P1 (mocks) | transactions du lot de test envoyées en revue, triées par incertitude décroissante, avec leurs facteurs |
| `demo_explanations.json` | P4 | explications des 3 transactions du simulateur (normal, fraude, incertain) |
| `shap_global.json`, `shap_global.csv` | P4 (ML Analytics) | importance globale des variables, par groupe |
| `explain_params.json` | P3 | paramètres du calcul d'explication (correspondance des variables, échelle de calibration, valeur de base) |
| `explain_reference.py` | P3 | calcul d'explication pour n'importe quelle transaction (numpy, pandas, xgboost) |
| `explain_golden_cases.json` | P3 | cas de test (29 features → facteurs attendus) |
| `fig_shap_global.png`, `fig_shap_demo.png` | README | figures de référence |

## 2. Formats (identiques aux contrats gelés)

- `shap_factors` : `human-review-contract.json` — `{"feature": "V14 = -3.215", "contribution": 1.0211, "type": "fraud_risk" | "safe" | "neutral"}`.
- `factors` : `risk-score-contract.json` — `{"f": "V14", "c": 1.0211}`.
- Chaque transaction de `review_explanations.json` contient en plus `base_value`, `others_sum` (somme des variables non affichées), `probability`, `uncertainty_score`, `decision`, `predicted_class`, `true_class` (démonstration uniquement).
- **Unité : log-odds calibrés.** `base_value + somme des contributions affichées + others_sum = logit(probability)`. `type` : `fraud_risk` si contribution > 0,05, `safe` si < −0,05, sinon `neutral`.
- 7 facteurs par transaction (comme la maquette 3), triés par valeur absolue décroissante.

## 3. Comment P3 calcule l'explication en production (proposition à valider avec P3 et P1)

Le contrat `/predict` actuel ne renvoie pas de facteurs. Proposition : **un point d'entrée séparé `POST /explain`**, appelé **uniquement pour les transactions envoyées en revue** (pas à chaque requête, pour ne pas alourdir la latence).

1. Copier `explain_reference.py` dans `mlops-serving/app/explain.py` ; charger `explain_params.json` une fois au démarrage.
2. `POST /explain` reçoit les 29 features ; il appelle `explain(pipeline, features, explain_params)` ; il renvoie `shap_factors`, `factors`, `others_sum`, `base_value`.
3. P1 (risk-service) appelle `/explain` pour les transactions `HUMAN_REVIEW`, remplit le champ `factors` du contrat risk-score et transmet `shap_factors` à la file de revue.
4. Test PyTest (exigé par la CI de P5) :

```python
import json, pathlib, joblib, pytest
from app.explain import explain

ART = pathlib.Path("ml-research/artifacts/explainability")
PARAMS = json.loads((ART / "explain_params.json").read_text(encoding="utf-8"))
CASES = json.loads((ART / "explain_golden_cases.json").read_text(encoding="utf-8"))["cases"]
PIPE = joblib.load("ml-research/artifacts/champion/model.joblib")

@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_explain_golden(case):
    out, exp = explain(PIPE, case["features"], PARAMS), case["expected"]
    assert [f["feature"] for f in out["shap_factors"]] == [f["feature"] for f in exp["shap_factors"]]
    assert [f["type"] for f in out["shap_factors"]] == [f["type"] for f in exp["shap_factors"]]
    for a, b in zip(out["factors"], exp["factors"]):
        assert a["c"] == pytest.approx(b["c"], abs=1e-4)
```

Les dépendances sont celles du modèle (`xgboost` déjà requis). Si le modèle champion change, ces fichiers doivent être régénérés par P2.

## 4. Pour P4 (file de revue, maquette 3)

- Afficher `shap_factors` : barre **rouge** pour `fraud_risk`, **verte** pour `safe`, grise pour `neutral` ; longueur proportionnelle à `|contribution|` rapportée à la plus grande contribution de la transaction.
- Libellés **génériques** (V4, V14…) : décision de l'ADR-003, confirmée par P2.
- **Afficher en permanence la mention** : « Variables anonymisées : l'explication décrit le comportement du modèle, pas la cause de la fraude. »
- Ne pas afficher les contributions comme des probabilités ni des pourcentages : ce sont des **log-odds** (un +1 multiplie les cotes de fraude par environ 2,7).
- Les valeurs de la maquette 3 (merchant_category, ip_country_risk…) sont fictives : utiliser `review_explanations.json` pour les mocks.
- Pour la grande majorité des transactions en revue du lot de test (environ 85 %), le premier facteur est V4 ou V14 (voir `review_explanations.json`) : **ne pas mettre en avant le premier facteur comme explication spécifique**. L'information propre à chaque transaction se lit surtout dans les facteurs suivants : afficher les 7 facteurs, pas seulement le premier.

## 5. Limites (à ne pas sur-promettre)

- SHAP décrit comment le **modèle** arrive à son score. Ce n'est pas une explication causale et V1..V28 n'ont pas de signification métier.
- Variables corrélées : le crédit se partage arbitrairement entre elles.
- Les importances globales sont calculées sur le lot de test (95 fraudes) : à lire comme indicatives.
- Une explication n'a de sens que pour le modèle de la version indiquée dans `explain_params.json` (`model_version`).
