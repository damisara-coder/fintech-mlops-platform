# ADR-003 — Addendum P2.9 : libellés SHAP génériques confirmés

## Statut
Confirmation côté Profil 2 (l'ADR-003 attendait cette confirmation).

## Décision confirmée
Le panneau d'explication affiche les variables du modèle : **V1..V28 et Amount**. P2 confirme ces libellés génériques et n'introduit aucun mapping métier :
la transformation PCA d'origine est inconnue et non inversible.

## Ce que montre la mesure (lot de test)
- Variables les plus influentes (importance moyenne |SHAP|) : V4, V14, V12, V10, V3.
- Recouvrement du top 5 avec la méthode par permutation : 2/5 ; avec le gain XGBoost : 2/5.
- Explications calculées par TreeSHAP exact (XGBoost natif), contrôlé par additivité (écart 1e-05).

## À écrire dans l'interface et le README
SHAP décrit comment le **modèle** arrive à son score ; ce n'est pas une cause métier. Les variables V1..V28 n'ont pas de signification interprétable.

## Évolution future
Une vraie ingénierie de variables métier (marchand, pays, ancienneté du compte) permettrait des explications lisibles : à citer comme perspective.
