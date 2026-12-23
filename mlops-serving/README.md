# Module MLOps & Model Serving (Profil 3)

> **Propriétaire exclusif** : Profil 3 (MLOps & FastAPI Model Serving Engineer)
> **Tâches couvertes** : T5 (MLflow & MLOps), T6 (service FastAPI `/predict`)

Ce dossier transforme le modèle champion du Profil 2 en service de production : versionné
dans MLflow, validé à l'entrée, observable (Prometheus) et remplaçable à chaud.

---

## 1. En bref

| Élément | Valeur |
|---|---|
| Service | FastAPI, port **8000** |
| Serveur MLflow | port **5000** (SQLite) |
| Modèle servi | `fraud-xgboost-1.0.0` : pipeline scikit-learn + XGBoost 3.2.0 |
| Entrée | 29 features : `V1`..`V28` + `Amount` (pas de `Time`) |
| Contrat | [`docs/contracts/predict-contract.json`](../docs/contracts/predict-contract.json) v2.0.0 |
| Incertitude | calibration de Platt + ensemble de prédiction conforme (P2.6) |
| Tests | 80 tests PyTest |

Endpoints :

| Route | Rôle |
|---|---|
| `POST /predict` | prédiction, probabilité calibrée, incertitude, intervalle, version |
| `POST /explain` | facteurs SHAP d'une transaction (à appeler seulement pour les transactions en revue) |
| `GET /health` | 200 si un modèle est chargé, 503 sinon |
| `GET /metrics` | métriques Prometheus |
| `POST /admin/reload` | recharge le modèle sans redémarrer (désactivé par défaut) |

---

## 2. Structure du dossier

```text
mlops-serving/
├── app/
│   ├── main.py             # routes, métriques, validation des erreurs
│   ├── schemas.py          # modèles Pydantic (requête / réponse)
│   ├── model_loader.py     # chargement unique du modèle (joblib ou MLflow), canary
│   ├── predictor.py        # modèle factice (DummyPredictor) pour les démos et tests
│   ├── uncertainty.py      # calcul d'incertitude de P2 (Python pur), copie de référence
│   └── explain.py          # explication SHAP de P2, copie de référence
├── scripts/
│   ├── log_benchmark.py            # benchmark 5 modèles (P2.4) -> MLflow
│   ├── log_stat_validation.py      # validation statistique (P2.5) -> MLflow
│   ├── log_champion.py             # champion (P2.7) -> Registry, alias production
│   ├── registry.py                 # alias du Registry (démo, liste, promotion, retour arrière)
│   ├── prepare_model_package.py    # prépare model/ pour l'image Docker
│   ├── benchmark_latency.py        # mesure de latence de /predict et /explain
│   └── pipeline.py                 # pipeline reproductible en une commande
├── tests/                  # PyTest
├── init_experiments.py     # crée les experiments MLflow
├── requirements.txt        # dépendances de production (versions exactes)
├── requirements-dev.txt    # tests et MLflow
└── README.md
```

Le Dockerfile du service est dans `devops-k8s/docker/ml-service.Dockerfile` (Profil 5).

---

## 3. Installation et lancement

```bash
pip install -r requirements.txt -r requirements-dev.txt
```

Versions exactes (celles du modèle, voir `ml-research/artifacts/champion/requirements-serving.txt`) :
scikit-learn 1.9.1, xgboost 3.2.0, numpy 2.4.3, pandas 2.3.3, scipy 1.17.1, joblib 1.6.0.
Un modèle sérialisé avec d'autres versions peut ne pas se charger : ne pas les modifier sans
relancer `ml-research/artifacts/champion/verify_package.py`. Le modèle a été produit en
Python 3.11.9 ; l'image Docker utilise `python:3.11`, le chargement a aussi été validé en 3.12.

Lancer l'API sur le champion (depuis `mlops-serving/`) :

```bash
# Linux / macOS
MODEL_URI=../ml-research/artifacts/champion/model.joblib \
EXPLAIN_PARAMS=../ml-research/artifacts/explainability/explain_params.json \
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

```bat
:: Windows (cmd)
set MODEL_URI=..\ml-research\artifacts\champion\model.joblib
set EXPLAIN_PARAMS=..\ml-research\artifacts\explainability\explain_params.json
python -m uvicorn app.main:app --port 8000
```

Le chargement prend environ 20 secondes. Sans `MODEL_URI` (ou avec `MODEL_URI=dummy`), le service
répond avec un modèle factice déterministe : utile pour les démos et les tests d'intégration.

> `model.joblib` n'est pas versionné : le `.gitignore` racine exclut `*.joblib`. Il est fourni
> par le Profil 2 (empreinte SHA-256 dans `ml-research/artifacts/champion/MANIFEST.json`).

---

## 4. Contrat de `POST /predict` (v2.0.0)

Requête :

```json
{"tx_id": "TX-9F219", "features": {"V1": -1.36, "...": 0.0, "V28": -0.02, "Amount": 550.0}}
```

- 29 features obligatoires, aucun champ inconnu (donc pas de `Time`).
- `Amount >= 0`. `NaN` et `Infinity` sont refusés.
- Toute entrée invalide renvoie **422** avec `{"detail": [{"loc", "msg", "type"}]}` (la valeur reçue n'est pas renvoyée).

Réponse :

| Champ | Définition |
|---|---|
| `prediction` | 1 si `probability >= 0.5`, sinon 0 |
| `probability` | probabilité de fraude **calibrée** (Platt), pas la sortie brute du modèle |
| `uncertainty_score` | dans [0, 1] ; `> 0.5` si et seulement si `is_uncertain` |
| `is_uncertain` | l'ensemble de prédiction conforme ne contient pas exactement une classe |
| `interval` | fréquence réelle de fraude (IC à 95 %, Wilson) parmi les transactions de score comparable du lot de calibration ; ce n'est **pas** un intervalle de confiance sur le score |
| `model_version` | version du modèle qui a répondu |
| `latency_ms` | durée du calcul en millisecondes |

FastAPI n'applique pas les seuils 0,5 / 0,90 : la décision (`APPROVED`, `BLOCKED`,
`HUMAN_REVIEW`) reste celle du risk-service (règle §4.1 du cadrage). Les champs métier
(marchand, pays...) ne sont pas envoyés au modèle : voir
[ADR-003](../docs/decisions/ADR-003-features-modele-vs-champs-metier.md).

### `POST /explain`

Même corps que `/predict`. Renvoie `shap_factors` (format `human-review-contract`),
`factors` (format `risk-score-contract`), `others_sum`, `base_value` et `model_version`.
Les contributions sont en **log-odds calibrés** (pas des probabilités) ; les variables V1..V28
sont anonymisées : l'explication décrit le comportement du modèle, pas la cause d'une fraude.
Répond **503** sans modèle réel ni `explain_params.json`. Contrat :
[`docs/contracts/explainability-contract.md`](../docs/contracts/explainability-contract.md).

---

## 5. Choix du modèle (`MODEL_URI`)

| `MODEL_URI` | Comportement |
|---|---|
| vide ou `dummy` | modèle factice |
| `chemin/vers/model.joblib` | modèle local ; `meta.json` et `uncertainty.json` sont lus dans le même dossier |
| `models:/fraud-model@production` | alias du Registry MLflow |
| `models:/fraud-model/1`, `runs:/<run_id>/model` | version ou run précis |

Un modèle annoncé mais illisible **bloque le démarrage**. `MODEL_FALLBACK_DUMMY=true` autorise
le repli sur le modèle factice (démo uniquement).

### Variables d'environnement

| Variable | Défaut | Rôle |
|---|---|---|
| `MODEL_URI` | vide | source du modèle |
| `MODEL_FALLBACK_DUMMY` | false | repli sur le modèle factice si le chargement échoue |
| `EXPLAIN_PARAMS` | automatique | chemin de `explain_params.json` (sinon cherché à côté du modèle) |
| `UNCERTAINTY_THRESHOLD` | 0.6 | règle d'incertitude provisoire, utilisée seulement sans `uncertainty.json` |
| `MLFLOW_TRACKING_URI` | `http://127.0.0.1:5000` | serveur MLflow (chargement par alias) |
| `MODEL_VERSION` | vide | libellé de version pour une URI `runs:/` |
| `CANARY_URI` | vide | modèle canary |
| `CANARY_PERCENT` | 0 | part du trafic envoyée au canary |
| `ENABLE_ADMIN` | false | active `POST /admin/reload` |
| `SIMULATE_DELAY_MS` | 0 | latence artificielle (tests Resilience4j de P1) |
| `SIMULATE_ERROR_RATE` | 0 | taux d'erreurs 503 simulées |

---

## 6. MLflow (T5)

```bash
mlflow server --host 127.0.0.1 --port 5000 \
  --backend-store-uri sqlite:///mlflow-data/mlflow.db \
  --default-artifact-root ./mlflow-data/artifacts
```

Interface : http://127.0.0.1:5000. Experiments : `fraud-benchmark`, `fraud-uncertainty`, `fraud-champion`.

| Script | Rôle |
|---|---|
| `python init_experiments.py` | crée les 3 experiments |
| `python scripts/log_benchmark.py` | benchmark de P2.4 (5 runs, 5 folds x 1 graine) |
| `python scripts/log_stat_validation.py` | validation statistique de P2.5 (5 runs + 1 run de synthèse, 10 folds x 5 graines) |
| `python scripts/log_champion.py` | enregistre le champion dans le modèle `fraud-model`, alias `production` |
| `python scripts/registry.py list --name fraud-model` | versions et alias |
| `python scripts/registry.py alias --name fraud-model --alias production --version N` | promotion ou retour arrière |

Le Registry utilise des **alias** (`production`, `staging`) et non les stades, dépréciés dans
MLflow 2.16.

### Pipeline reproductible

| Étape | Qui / commande |
|---|---|
| Préparation, benchmark, validation statistique, incertitude, package | Profil 2 : notebooks et `ml-research/src/` |
| Vérification du package | `python ml-research/artifacts/champion/verify_package.py` |
| Enregistrement du benchmark et des tests statistiques | `log_benchmark.py`, `log_stat_validation.py` |
| Enregistrement du champion | `log_champion.py` |
| Déploiement | `MODEL_URI=models:/fraud-model@production`, ou image Docker (section 8) |

Commande unique (serveur MLflow démarré) : `python scripts/pipeline.py`. Elle vérifie le package
de P2 contre son `MANIFEST.json`, enregistre le benchmark, la validation statistique et le champion
dans MLflow, pose l'alias `production`, puis charge `models:/fraud-model@production` et rejoue les
trois transactions de démonstration (durée : environ 45 secondes). `--steps check smoke` n'exécute
que certaines étapes. Chaque exécution complète ajoute des runs et une nouvelle version de `fraud-model`.

### Rechargement à chaud, retour arrière, canary

- `POST /admin/reload` relit l'alias et remplace le modèle sans redémarrer (désactivé par défaut,
  `ENABLE_ADMIN=true`). Il n'est **pas authentifié** : le garder en réseau interne.
- Retour arrière : `registry.py alias --alias production --version <ancienne>` puis `POST /admin/reload`.
- Canary : `CANARY_URI=models:/fraud-model@staging` et `CANARY_PERCENT=5`. Le tirage est aléatoire à
  chaque requête (pas de collage par transaction). `model_version` indique le modèle qui a répondu.

---

## 7. Résultats du modèle (produits par le Profil 2)

### Benchmark et validation statistique (P2.4, P2.5)

Validation croisée répétée 10 plis x 5 graines, métrique principale PR-AUC. Friedman : p < 0,001.

| Modèle | PR-AUC moyen | Rang moyen |
|---|---|---|
| **XGBoost** | **0,8356** | 1,70 |
| Random Forest | 0,8286 | 2,28 |
| MLP | 0,8054 | 2,58 |
| SVM (RBF) | 0,7539 | 4,12 |
| Régression logistique | 0,7383 | 4,32 |

XGBoost est significativement meilleur que MLP, SVM et la régression logistique (Wilcoxon corrigé
par Holm). Il n'est **pas** significativement meilleur que le Random Forest en PR-AUC
(p Holm = 0,28) ; il est retenu parce que ses probabilités sont significativement plus fiables
(Brier, p Holm = 0,002), ce dont dépendent les seuils de décision et l'incertitude.

### Incertitude (P2.6)

Calibration de Platt, ensemble de prédiction conforme avec une marge par classe
(`alpha` légitime = 0,002, `alpha` fraude = 0,25). Mesures sur le lot de test, évalué une seule fois :

| Mesure | Valeur |
|---|---|
| Transactions envoyées en revue | 0,22 % (123 sur 56 746) |
| Erreurs du modèle évitées | 13 sur 29 (45 %, IC 95 % 26-64 %) |
| Couverture des légitimes | 99,82 % (cible 99,8 %) |
| Couverture des fraudes | **63 %** (IC 95 % 53-73 %) pour une cible de 75 % |
| Fraudes approuvées automatiquement | 15 sur 95 (score trop bas : le modèle ne les voit pas) |

Le taux de revue de 1,7 % visé par le cadrage n'est pas atteint : la valeur mesurée est de 0,22 %.

### Limites à ne pas sur-promettre

- Il faut dire « 75 % visés, 63 % observés », pas « 75 % des fraudes couvertes ».
- Peu d'erreurs de référence (29) et de fraudes (95) : les intervalles de confiance sont larges.
- Les plis d'une validation croisée répétée ne sont pas indépendants : p-values et IC légèrement optimistes.
- Hyperparamètres par défaut pour tous les modèles ; validation sur le lot d'entraînement.
- En cas de dérive des données, la couverture n'est plus garantie : il faut refaire P2.6 sur des données récentes.
- Les explications SHAP portent sur des variables anonymisées et ne sont pas causales.

---

## 8. Docker et Kubernetes

Le conteneur doit contenir `model.joblib`, `meta.json`, `uncertainty.json` et `explain_params.json`
dans le même dossier :

```bash
python mlops-serving/scripts/prepare_model_package.py     # vérifie le SHA-256, crée mlops-serving/model/
docker build -f devops-k8s/docker/ml-service.Dockerfile -t fintech/ml-service:champion mlops-serving
docker run --rm -p 8000:8000 -e MODEL_URI=/app/model/model.joblib fintech/ml-service:champion
```

Dans Kubernetes : `MODEL_URI=/app/model/model.joblib` (ConfigMap), sonde `/health`, et un seul
worker `uvicorn` par pod, la mise à l'échelle étant assurée par le HPA.

---

## 9. Observabilité

| Métrique | Type | Rôle |
|---|---|---|
| `predict_requests_total{status}` | compteur | requêtes `/predict` (ok, error) |
| `predict_uncertain_total` | compteur | prédictions avec `is_uncertain = true` |
| `predict_latency_seconds` | histogramme | latence d'inférence |
| `predict_by_model_version_total{model_version}` | compteur | répartition par version (suivi du canary) |
| `model_info{model_version}` | jauge | version actuellement servie |
| `explain_requests_total{status}` | compteur | requêtes `/explain` |

### Latence (mesure locale indicative)

Mesurée sur un portable Windows où le client et le serveur partagent le processeur, avec
`scripts/benchmark_latency.py` sur les 236 transactions de l'échantillon de vérification de P2.
Objectif : p95 < 120 ms.

| Configuration | Résultat |
|---|---|
| Modèle + incertitude, sans HTTP (P2, local) | médiane 20 ms, p95 23 ms |
| `/predict`, 1 client | p95 de l'ordre de 25 à 54 ms selon l'essai |
| `/predict`, 4 et 8 clients, 1 processus | p95 de 136 à 431 ms : le processus unique sature |
| `/predict`, 4 et 8 clients, 4 processus | p95 de 41 ms (4 clients) et 101 ms (8 clients) |
| `/explain`, 1 client | environ 8 ms de plus que `/predict` |

Ces mesures varient d'un essai à l'autre. Les résultats de charge de référence sont ceux de
k6 sur le cluster (Profil 5).

---

## 10. Tests

```bash
python -m pytest -q       # depuis mlops-serving/
```

| Fichier | Contenu |
|---|---|
| `test_predict.py` | contrat, entrées invalides, `/health` 200 et 503, `/metrics` |
| `test_edge_cases.py` | `NaN`, `Infinity`, montants limites, JSON invalide, pannes simulées, administration, métriques |
| `test_golden.py` | 23 cas de référence de l'incertitude (P2), à 1e-9 près |
| `test_champion_e2e.py` | champion réel sur l'échantillon de P2 et les 3 transactions de démo (ignoré si `model.joblib` est absent) |
| `test_explain.py` | cas de référence de l'explication ; 503 sans modèle réel |
| `test_model_loader.py`, `test_loader_failures.py`, `test_loader_dummy.py` | chargement, repli, erreurs |
| `test_canary.py` | répartition du canary |
| `test_pipeline.py` | contrôle du package champion (fins de ligne, modèle modifié, fichier manquant) |

`tests/conftest.py` efface les variables d'environnement du service avant chaque test.
