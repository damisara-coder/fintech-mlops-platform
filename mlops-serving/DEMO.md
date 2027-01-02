# Démonstration : partie MLOps (Profil 3)

Durée visée : **40 secondes** (créneau « MLflow » du scénario, §11 du cadrage). Une version courte
de 25 secondes est indiquée en fin de document.

Message à faire passer : **le modèle en production est versionné, lié à une preuve statistique,
et on peut le remplacer ou revenir en arrière sans redémarrer le service.**

---

## 1. Préparation (avant d'enregistrer)

Quatre terminaux, tous dans `mlops-serving/` avec le `.venv` activé (`.venv\Scripts\activate`),
sauf le premier qui peut être n'importe où.

**Terminal A : serveur MLflow** (à laisser ouvert)

```bat
mlflow server --host 127.0.0.1 --port 5000 --backend-store-uri sqlite:///mlflow-data/mlflow.db --default-artifact-root ./mlflow-data/artifacts
```

**Terminal B : deux versions du champion contenant `explain_params.json`**

```bat
.venv\Scripts\python.exe scripts\pipeline.py --steps champion
.venv\Scripts\python.exe scripts\registry.py list --name fraud-model
```

La commande `list` doit montrer l'alias `production` sur la dernière version (notée **N**).
La version précédente (**N-1**) doit avoir été créée par `log_champion.py` après le correctif de
`/explain` (version 3 ou plus récente) : les versions 1 et 2 n'ont pas `explain_params.json`,
donc `/explain` y répondrait 503. Si **N-1** est 2 ou moins, relance la première commande une fois.

**Terminal C : API sur l'alias `production`** (lancer au moins 40 secondes avant la prise)

```bat
set MODEL_URI=models:/fraud-model@production
set ENABLE_ADMIN=true
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

Attendre `Application startup complete`.

**Terminal D : commandes de la démonstration** (écrites d'avance, à coller)

```bat
.venv\Scripts\python.exe -c "import httpx;print(httpx.get('http://127.0.0.1:8000/health').json())"
```

```bat
.venv\Scripts\python.exe -c "import json,httpx;d=json.load(open('../ml-research/artifacts/champion/demo_transactions.json',encoding='utf-8'))['transactions'];[print(t['scenario'], {k:v for k,v in httpx.post('http://127.0.0.1:8000/predict',json={'tx_id':'T','features':t['features']}).json().items() if k in ('prediction','probability','is_uncertain','model_version')}) for t in d]"
```

```bat
.venv\Scripts\python.exe scripts\registry.py alias --name fraud-model --alias production --version N-1
```

```bat
.venv\Scripts\python.exe -c "import httpx;print(httpx.post('http://127.0.0.1:8000/admin/reload').json())"
```

Remplacer `N-1` par le numéro réel (par exemple `3`). Attention : sans `--name fraud-model`, la commande
agit sur le modèle de démonstration `fraud-model-demo`.

**Dans le navigateur** : `http://127.0.0.1:5000`, onglet **Models**, modèle `fraud-model`. Dans
l'experiment `fraud-benchmark`, supprimer les runs en double pour que la liste soit lisible et trier
par date.

---

## 2. Déroulé (40 s)

| Temps | À l'écran | Ce qu'on dit |
|---|---|---|
| 0:00 - 0:12 | MLflow, **Models > fraud-model** : l'alias `production` sur la version N. Puis `fraud-benchmark` : comparer les 5 runs `stat-*` | « Le champion XGBoost est en production parce que la validation statistique l'a désigné : dix plis, cinq graines, test de Friedman significatif. » |
| 0:12 - 0:22 | Terminal D : la commande `health`, puis les trois transactions | « Le service annonce la version qu'il sert. Une transaction normale, une fraude, une incertaine : le modèle refuse de trancher sur la dernière. » |
| 0:22 - 0:38 | Terminal D : `registry.py alias ... --version N-1`, puis `reload`, puis `health` | « Retour arrière : on déplace l'alias, on recharge, la version servie change, sans redémarrer ni perdre de requête. » |
| 0:38 - 0:40 | `health` affiche `fraud-model-vN-1` | « Un modèle qui dégrade les métriques se retire en quelques secondes. » |

Résultats attendus à l'écran :

| Commande | Sortie attendue |
|---|---|
| `health` (avant) | `model_version: fraud-model-vN` |
| Trois transactions | `normal` : `prediction 0`, `is_uncertain False` ; `fraude` : `prediction 1`, `is_uncertain False` ; `incertain` : `prediction 0`, `is_uncertain True` |
| `reload` | `{'status': 'reloaded', 'model_version': 'fraud-model-vN-1'}` |
| `health` (après) | `model_version: fraud-model-vN-1` |

Valeurs des trois transactions (modèle champion) : normale p = 0,000011 ; fraude p = 0,9925 ;
incertaine p = 0,2283 avec un score d'incertitude de 0,997.

Le rechargement d'un champion depuis MLflow demande un peu de temps : **non chronométré**, à mesurer
à la répétition et à couper au montage si besoin.

---

## 3. Chiffres à dire (mesurés) et chiffres à ne pas dire

Le scénario du cadrage (§11) et les maquettes contiennent des valeurs d'exemple qui **ne
correspondent pas aux mesures**. À dire en vidéo, uniquement les valeurs mesurées :

| Sujet | Valeur mesurée | Valeur du cadrage ou des maquettes : ne pas dire |
|---|---|---|
| Test de Friedman | p < 0,001 | p = 0,0003 |
| XGBoost contre Random Forest (PR-AUC) | écart **non significatif** (p Holm = 0,28) ; XGBoost est retenu pour ses probabilités plus fiables (Brier, p Holm = 0,002) | « Wilcoxon XGBoost contre Random Forest : p = 0,004, significatif » |
| XGBoost contre MLP, SVM, régression logistique | significativement meilleur (Wilcoxon corrigé par Holm) | |
| PR-AUC moyen du champion | 0,8356 | 0,704 |
| Transactions envoyées en revue | 0,22 % (123 sur 56 746) | 1,7 % |
| Erreurs du modèle évitées par l'abstention | 13 sur 29 (45 %, IC 95 % 26-64 %) | 38 % |
| Couverture des fraudes | 63 % observée pour 75 % visée | |
| Fraudes non vues par le modèle | 15 sur 95 | |
| Latence | `/predict` : p95 de l'ordre de 25 à 54 ms avec 1 client (mesure locale) | 42 ms, 38 ms |

Phrase prudente pour la couverture : « 75 % visés, 63 % observés ». Les variables V1..V28 sont
anonymisées : dire que l'explication décrit le comportement du modèle, pas la cause de la fraude.

---

## 4. Si quelque chose ne marche pas

| Problème | Solution |
|---|---|
| Le serveur MLflow ne répond pas | montrer la capture d'écran de `Models > fraud-model` préparée à l'avance |
| `reload` échoue ou tarde | montrer `registry.py list --name fraud-model` (l'alias déplacé), puis relancer l'API ; couper au montage |
| `health` ne répond pas | l'API charge encore le modèle (environ 20 s) : attendre `Application startup complete` |
| Toute la démonstration plante | règle R7 du cadrage : la vidéo est enregistrée et montée avant le jour J ; enregistrer en plusieurs prises |

Prévoir avant la prise : une capture de `Models > fraud-model`, une du tableau de comparaison
des runs `stat-*`, et la sortie de `registry.py list`.

---

## 5. Version courte (25 s)

1. `health` : version servie (5 s).
2. `registry.py alias ... --version N-1`, puis `reload`, puis `health` : la version change (15 s).
3. Conclusion : « Retour arrière sans redémarrage » (5 s).

Après la prise, remettre l'alias `production` sur la version N et recharger.
