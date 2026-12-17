# Package champion — fraud-xgboost-1.0.0

Produit par le Profil 2 (P2.7). **Ne pas modifier les fichiers à la main** : toute modification invalide MANIFEST.json.

## Contenu
| Fichier | Rôle |
|---|---|
| model.joblib | pipeline complet (prétraitement + XGBoost) ; reçoit les colonnes BRUTES |
| meta.json | version, colonnes d'entrée, performances, latence, versions des bibliothèques, preuve statistique |
| feature_schema.json | schéma des features (identique au contrat docs/contracts/fraud-features) |
| uncertainty.json | calibration + seuils conformes + intervalles : clé `params` |
| uncertainty_reference.py | calcul de l'incertitude en Python pur (à copier dans mlops-serving/app/) |
| golden_cases.json | cas de test du calcul d'incertitude |
| verification_sample.json | transactions du lot de test + sorties attendues |
| demo_transactions.json | 3 transactions réelles pour le simulateur : normal, fraude, incertain |
| requirements-serving.txt | versions EXACTES des bibliothèques |
| verify_package.py | contrôle complet dans l'environnement courant |
| MANIFEST.json | sommes de contrôle SHA-256 |

## Utilisation par le serving
1. Installer les versions de `requirements-serving.txt`.
2. **Avant toute intégration** : `python verify_package.py` (doit afficher « TOUT EST BON »).
3. `MODEL_URI` = chemin de `model.joblib` (le `model_loader` lit `meta.json` situé à côté).
4. Remplacer le calcul provisoire d'incertitude par `uncertainty_reference.apply(p_raw, params)`.

## Limites
Voir `uncertainty.json` (clé `limits`) et docs/contracts/uncertainty-contract.md.
