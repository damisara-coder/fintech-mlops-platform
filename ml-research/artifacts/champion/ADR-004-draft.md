# ADR-004 — Modèle champion : XGBoost, version fraud-xgboost-1.0.0

## Statut
Proposé par le Profil 2. À valider avec P3 (serving) et P1 (risk-service).

## Décision
Le modèle en production initiale est **XGBoost**, livré dans `ml-research/artifacts/champion/`.

## Justification statistique (P2.5)
- Test de Friedman sur la PR-AUC (50 plis appariés) : chi2(4) = 107.6, p = 2.3e-22.
- Règle de décision écrite avant les résultats : Friedman significatif (p < 0.001). Meilleur rang moyen : XGBoost. Candidats = [XGBoost, Random Forest]. Filtre latence p95 < 120 ms : candidats restants = [XGBoost, Random Forest]. Brier : XGBoost est le meilleur et [Random Forest] sont significativement moins bons -> restent [XGBoost]. Un seul candidat : XGBoost.

## Performance mesurée (lot de test, 95 fraudes)
- PR-AUC 0.824 [0.747 ; 0.891], MCC 0.834, Brier 0.000462 (calibré).
- Latence d'une prédiction : médiane 17.97 ms, p95 21.71 ms (SLO : 120 ms).

## Conséquences
- Les seuils d'incertitude (P2.6) sont liés à ce modèle : le remplacer impose de refaire P2.6.
- Le serving doit installer les versions de `requirements-serving.txt`.

## Limites
Peu de fraudes de test : intervalles larges. Une partie des fraudes reste invisible au modèle (voir ADR-002, addendum).
