# Data Science — Profil 2 (benchmark, validation statistique, incertitude, explicabilité)

> Document **généré** le 27/12/2026 par `scripts/build_readme.py` à partir des fichiers de `artifacts/`. Pour mettre à jour un chiffre, relancer le notebook concerné puis ce script : ne pas modifier les tableaux à la main.

**Tâches couvertes** : T2 (benchmark), T3 (validation statistique), T4 (incertitude), T7 (projections et explicabilité).

## Sommaire

1. En bref
2. Données et protocole
3. Benchmark des 5 modèles
4. Validation statistique
5. Quantification d'incertitude
6. Modèle champion livré
7. Projections PCA, t-SNE et UMAP
8. Explicabilité
9. Analyse d'erreurs
10. Limites et honnêteté scientifique
11. Reproduire les résultats
12. Glossaire

## 1. En bref

| Indicateur | Valeur |
|---|---|
| Modèle champion | XGBoost (fraud-xgboost-1.0.0) |
| PR-AUC en validation croisée (50 plis) | 0,836 |
| PR-AUC sur le lot de test | 0,824 [0,747 ; 0,891] |
| Transactions envoyées en revue humaine | 0,22 % du volume |
| Erreurs du modèle évitées par la revue | 13 sur 29 (45 %) |
| Fraudes non vues (approuvées automatiquement) | 15 sur 95 |
| Latence d'une prédiction (modèle + incertitude, p95) | 21,7 ms (objectif < 120 ms) |

**Ce qui est démontré** : le choix du modèle repose sur des tests statistiques appariés avec correction pour comparaisons multiples (section 4) ; le système s'abstient quand il est incertain et la transaction part en revue humaine (section 5) ; les transactions jugées certaines ont un taux d'erreur très inférieur à celles jugées incertaines (section 9).

**Ce qui n'est pas démontré, et que nous disons** : une partie des fraudes ressemble aux légitimes pour le modèle et passe sans revue ; la couverture observée des fraudes (63 %) est inférieure à la cible (75 %, p = 0,032) ; le score d'incertitude conforme ne repère pas mieux les erreurs qu'un score naïf (section 9) ; les explications SHAP décrivent le modèle, pas la cause d'une fraude (section 8). Tous les intervalles de confiance sont larges, car le lot de test ne contient que 95 fraudes.

## 2. Données et protocole (P2.1 à P2.3)

- **Jeu de données** : Credit Card Fraud (transactions de cartes bancaires européennes), 284 807 lignes brutes, 492 fraudes.
- **Nettoyage** : suppression de 1 081 lignes en double avant tout découpage, soit 283 726 transactions dont **473 fraudes (0,167 %)**.
- **Variables d'entrée** : V1 à V28 (composantes principales **anonymisées** du jeu d'origine) et `Amount` (transformé par log1p puis standardisé). La variable `Time` est exclue.
- **Déséquilibre de classes** : **aucun rééquilibrage** (ni SMOTE, ni sous-échantillonnage), décision documentée en P2.2 ; le déséquilibre est traité par le choix des métriques (PR-AUC, MCC) et par l'incertitude.
- **Découpage stratifié, graine 42** : trois lots disjoints, aux proportions de fraudes identiques. Le lot de **test n'est utilisé qu'une fois** pour la validation finale (P2.6) ; les autres analyses qui le lisent ensuite (P2.7 à P2.10) sont descriptives et ne règlent rien.

| Lot | Transactions | Fraudes | Part de fraudes |
|---|---|---|---|
| Entraînement (60 %) | 170 235 | 284 | 0,167 % |
| Calibration (20 %) | 56 745 | 94 | 0,166 % |
| Test (20 %) | 56 746 | 95 | 0,167 % |

*(Les « pourcentages de fraudes » identiques d'un lot à l'autre sont le résultat attendu d'un découpage stratifié.)*

## 3. Benchmark des 5 modèles (P2.4)

Cinq algorithmes ont été comparés avec les mêmes lots, le même prétraitement et la même graine : régression logistique, Random Forest, XGBoost, SVM à noyau RBF et réseau de neurones (MLP). Validation croisée stratifiée à 5 plis sur le lot d'entraînement (moyenne ± écart-type). **Le SVM est entraîné sur un sous-échantillon** (toutes les fraudes et 15 000 légitimes) avec correction des probabilités, car son coût est quadratique.

| Modèle | PR-AUC | ROC-AUC | F1 (seuil 0,5) | MCC (seuil 0,5) | Brier | Entraînement (s) |
|---|---|---|---|---|---|---|
| XGBoost | 0,8317 ± 0,0916 | 0,9798 ± 0,0174 | 0,8469 ± 0,0523 | 0,8506 ± 0,0513 | 0,000425 ± 0,000147 | 4,9 |
| Random Forest | 0,8260 ± 0,0839 | 0,9348 ± 0,0411 | 0,8366 ± 0,0439 | 0,8406 ± 0,0411 | 0,000454 ± 0,000111 | 44,5 |
| MLP | 0,7984 ± 0,0585 | 0,9671 ± 0,0203 | 0,7704 ± 0,0234 | 0,7758 ± 0,0195 | 0,000560 ± 0,000074 | 27,4 |
| SVM (RBF) | 0,7534 ± 0,1012 | 0,9649 ± 0,0149 | 0,7492 ± 0,0549 | 0,7508 ± 0,0534 | 0,000701 ± 0,000151 | 13,2 |
| Régression logistique | 0,7352 ± 0,0652 | 0,9788 ± 0,0175 | 0,6978 ± 0,0386 | 0,7096 ± 0,0371 | 0,000720 ± 0,000073 | 0,9 |

**Pourquoi PR-AUC et MCC plutôt que l'accuracy ?** Avec 0,17 % de fraudes, un modèle qui déclare tout « légitime » obtient 99,8 % de justesse sans détecter aucune fraude. La PR-AUC (aire sous la courbe précision-rappel) et le MCC (coefficient de corrélation de Matthews) ne se laissent pas tromper par ce déséquilibre. Les valeurs de F1 et de MCC sont calculées au seuil 0,5.

**Latence d'inférence** (lot de calibration, par transaction). La durée d'entraînement de ce second tableau est mesurée sur tout le lot d'entraînement ; celle du tableau précédent est la moyenne par pli de validation croisée (80 % du lot), d'où de légères différences :

| Modèle | latence médiane (ms) | latence p95 (ms) | entraînement (s) |
|---|---|---|---|
| XGBoost | 9,23 | 13,43 | 5,7 |
| MLP | 13,68 | 17,65 | 25,7 |
| Random Forest | 23,91 | 31,18 | 58,4 |
| Régression logistique | 13,58 | 26,98 | 1,1 |
| SVM (RBF) | 11,32 | 15,08 | 11,5 |

![Distribution des métriques par modèle (5 plis)](artifacts/benchmark/benchmark_boxplots.png)

## 4. Validation statistique (P2.5)

**Question** : les écarts observés entre modèles sont-ils réels, ou dus au hasard du découpage ?

**Protocole** : validation croisée stratifiée **répétée 10 plis × 5 répétitions = 50 blocs**, mêmes découpages pour les 5 modèles (données **appariées**), prétraitement réappris dans chaque pli, aucun rééquilibrage. Métrique principale **fixée à l'avance** : PR-AUC. Les scores sont calculés sur le lot d'entraînement uniquement ; ni le lot de calibration ni le lot de test ne servent à comparer les modèles (seules les latences de P2.4, mesurées à part, interviennent dans le filtre de la règle de décision).

**Test global (Friedman)** : χ²(4) = 107,6, p < 0,001, W de Kendall = 0,54 → au moins un modèle diffère des autres.

| Modèle | PR-AUC moyenne | Écart-type | IC 95 % (bootstrap) | Rang moyen | Plis gagnés |
|---|---|---|---|---|---|
| XGBoost | 0,836 | 0,075 | [0,813 ; 0,855] | 1,70 | 25 |
| Random Forest | 0,829 | 0,076 | [0,806 ; 0,849] | 2,28 | 12 |
| MLP | 0,805 | 0,090 | [0,780 ; 0,830] | 2,58 | 11 |
| SVM (RBF) | 0,754 | 0,095 | [0,727 ; 0,780] | 4,12 | 0 |
| Régression logistique | 0,738 | 0,090 | [0,713 ; 0,762] | 4,32 | 2 |

**Comparaisons par paires** (Wilcoxon signé apparié, p-values corrigées par **Holm** sur 10 comparaisons) : **7 sur 10** significatives ; **5 sur 7** le restent avec la correction de Nadeau-Bengio, plus prudente car les plis d'une validation croisée ne sont pas indépendants.

| Meilleur classé (A) | B | Écart moyen | IC 95 % | p (Holm) | d de Cohen | Signif. (Wilcoxon) | Signif. (Nadeau-Bengio) |
|---|---|---|---|---|---|---|---|
| XGBoost | Régression logistique | 0,0973 | [0,0804 ; 0,1154] | < 0,001 | 1,51 | oui | oui |
| XGBoost | SVM (RBF) | 0,0816 | [0,0673 ; 0,0960] | < 0,001 | 1,57 | oui | oui |
| Random Forest | Régression logistique | 0,0903 | [0,0731 ; 0,1085] | < 0,001 | 1,39 | oui | oui |
| Random Forest | SVM (RBF) | 0,0746 | [0,0603 ; 0,0890] | < 0,001 | 1,45 | oui | oui |
| MLP | Régression logistique | 0,0671 | [0,0498 ; 0,0849] | < 0,001 | 1,05 | oui | oui |
| MLP | SVM (RBF) | 0,0515 | [0,0319 ; 0,0702] | < 0,001 | 0,73 | oui | non |
| XGBoost | MLP | 0,0302 | [0,0149 ; 0,0471] | 0,002 | 0,51 | oui | non |
| XGBoost | Random Forest | 0,0070 | [-0,0019 ; 0,0159] | 0,280 | 0,22 | non | non |
| Random Forest | MLP | 0,0232 | [0,0080 ; 0,0401] | 0,280 | 0,39 | non | non |
| SVM (RBF) | Régression logistique | 0,0156 | [-0,0060 ; 0,0379] | 0,280 | 0,20 | non | non |

**Robustesse** : rang moyen de chaque modèle selon cinq métriques (1 = meilleur). Une conclusion qui tient pour toutes les métriques est plus solide.

| Modèle | PR-AUC | ROC-AUC | MCC | F1 | Brier |
|---|---|---|---|---|---|
| XGBoost | 1,70 | 1,84 | 1,69 | 1,69 | 1,48 |
| Random Forest | 2,28 | 4,12 | 1,87 | 1,87 | 2,02 |
| MLP | 2,58 | 3,16 | 2,69 | 2,69 | 2,78 |
| SVM (RBF) | 4,12 | 3,68 | 4,04 | 3,98 | 4,06 |
| Régression logistique | 4,32 | 2,20 | 4,71 | 4,77 | 4,66 |
| **Friedman : p** | < 0,001 | < 0,001 | < 0,001 | < 0,001 | < 0,001 |

**Choix du champion : XGBoost.** La règle a été écrite **avant** de lire les résultats :

1. Métrique principale fixée à l'avance : PR-AUC (adaptée aux classes très déséquilibrées).
2. Si le test de Friedman n'est pas significatif (p >= 0,05) : aucun modèle n'est démontré meilleur, les 5 sont candidats. Sinon, candidats = le meilleur rang moyen + tout modèle qui n'en est pas significativement différent (Wilcoxon-Holm, p_Holm >= 0,05).
3. Filtre dur : latence p95 mesurée en P2.4 < 120 ms (SLO du tableau de bord).
4. Parmi les candidats restants, départage dans cet ordre : (a) qualité des probabilités : on ne garde que les modèles NON significativement moins bons (Brier, Wilcoxon-Holm) que celui au Brier moyen le plus bas, car les seuils 0,5 / 0,9 de la règle de décision et le conformal de P2.6 reposent sur des probabilités fiables ; (b) latence p95 la plus basse ; (c) temps d'entraînement le plus court. Un écart non significatif ne départage pas : on passe au critère suivant.
5. ROC-AUC, MCC et F1 ne servent QUE de contrôle de robustesse : ils ne changent pas la décision.

Application de la règle : Friedman significatif (p < 0,001). Meilleur rang moyen : XGBoost. Candidats = [XGBoost, Random Forest]. Filtre latence p95 < 120 ms : candidats restants = [XGBoost, Random Forest]. Brier : XGBoost est le meilleur et [Random Forest] est significativement moins bon -> restent [XGBoost]. Un seul candidat : XGBoost.

Comparaison du champion avec chacun des autres modèles :

- contre **Régression logistique** : p_Holm < 0,001, différence significative (d de Cohen 1,51, écart moyen de PR-AUC 0,0973)
- contre **Random Forest** : p_Holm 0,280, différence **non démontrée** (d de Cohen 0,22, écart moyen de PR-AUC 0,0070)
- contre **SVM (RBF)** : p_Holm < 0,001, différence significative (d de Cohen 1,57, écart moyen de PR-AUC 0,0816)
- contre **MLP** : p_Holm 0,002, différence significative (d de Cohen 0,51, écart moyen de PR-AUC 0,0302)

![PR-AUC par pli et par modèle](artifacts/stat_validation/fig_boxplot_pr_auc.png)

![p-values de Wilcoxon corrigées par Holm](artifacts/stat_validation/fig_heatmap_holm.png)

![Diagramme de rangs moyens](artifacts/stat_validation/fig_cd_diagram.png)

![Écart du champion avec chaque autre modèle](artifacts/stat_validation/fig_forest_champion.png)

**Limites** : Environ 28 fraudes par pli de validation : scores par pli bruités (tests appariés pour compenser). Les plis d'une validation croisée répétée ne sont pas indépendants : p-values Wilcoxon et IC bootstrap légèrement optimistes ; analyse de sensibilité de Nadeau-Bengio fournie. SVM entraîné sur un sous-échantillon (15 000 légitimes + toutes les fraudes) avec correction des probabilités (Dal Pozzolo, 2015). Hyperparamètres par défaut pour tous les modèles (pas de réglage). Validation sur le lot d'entraînement uniquement ; le lot de test n'a pas été utilisé. F1 et MCC calculés au seuil 0,5, donc dépendants du seuil.

## 5. Quantification d'incertitude (P2.6)

**Idée** : le système ne décide que lorsqu'il est assez sûr. Quand le modèle ne peut pas trancher, la transaction part en **revue humaine** (human-in-the-loop). L'incertitude est apprise sur un lot **réservé** (calibration, jamais vu à l'entraînement) par **conformal prediction** (MAPIE).

**Étape 1 : calibration des probabilités.** Une probabilité est calibrée si, parmi les transactions notées 0,1, environ 10 % sont des fraudes. Trois options comparées hors échantillon sur le lot de calibration ; règle fixée à l'avance : ne calibrer que si le gain de Brier est significatif.

| Méthode | Brier avec | Brier sans | Plis améliorés | p (Wilcoxon) | Adoptée |
|---|---|---|---|---|---|
| platt | 0,000336 | 0,000346 | 21/25 | < 0,001 | oui |
| isotonic | 0,000328 | 0,000346 | 15/25 | 0,101 | non |

**Étape 2 : conformal à classe conditionnelle.** Avec 0,17 % de fraudes, un seuil unique (couverture « marginale », ce que fournit MAPIE clé en main) peut tenir sa garantie en ignorant presque toutes les fraudes. On apprend donc **deux seuils**, un par classe : une transaction est *plausiblement légitime* si son score est ≤ 0,0126, *plausiblement frauduleuse* si son score est ≥ 0,8684 ; si elle est plausible pour les deux classes ou pour aucune, elle est **incertaine**. Réglage : α_légitime = 0,002, α_fraude = 0,25 (couverture visée : 99,8 % des légitimes, 75 % des fraudes). Les seuils ont été vérifiés contre MAPIE.

**Règles écrites avant les résultats** :

1. Les probabilités sont calibrées (Platt ou isotonique) SEULEMENT si le Brier s'améliore de façon significative (Wilcoxon apparié, p < 0,05) en validation croisée sur le lot de calibration ; sinon on garde les probabilités brutes du champion.
2. Le conformal est à classe conditionnelle : un seuil pour les légitimes (alpha_legit) et un pour les fraudes (alpha_fraude). Un alpha unique est inadapté à 0,17 % de fraudes (démontré dans le notebook).
3. Contrainte de budget : taux de revue humaine <= 1,7 % du volume (cible du cadrage), avec alpha_fraude <= 0,3 (couverture des fraudes >= 70 %).
4. Parmi les couples (alpha_legit, alpha_fraude) respectant la contrainte, on retient celui qui réduit le plus les erreurs des décisions automatiques (validation croisée répétée sur le lot de calibration), puis, à égalité, celui qui envoie le moins de transactions en revue.
5. Le lot de TEST n'est utilisé qu'UNE fois, à la fin, pour valider. Aucun réglage après l'avoir regardé.

**Résultats sur le lot de test (évalué une seule fois)** :

- **123 transactions sur 56 746 envoyées en revue** (0,22 % du volume ; IC 95 % 0,18 % - 0,26 %). Le budget de 1,7 % n'est pas consommé : en envoyer davantage en revue n'évite que très peu d'erreurs supplémentaires (rendements fortement décroissants, voir la section 9).
- **Erreurs du modèle sans abstention : 29** ; **13 évitées** par la revue (45 %, IC 95 % 26 % - 64 %). Erreurs automatiques restantes : 16.
- **Fraudes approuvées automatiquement : 15 sur 95** : leur score est trop bas pour que le modèle les distingue des légitimes.
- **AUC du score d'incertitude pour repérer les erreurs** : 0,90 [0,82 ; 0,96].
- Estimation en validation croisée sur le lot de calibration (avant le test) : revue 0,23 %, réduction des erreurs 55 %.

**Couverture observée par classe** (garantie du conformal : couverture **moyenne** ≥ cible ; la couverture réellement obtenue fluctue avec la taille du lot de calibration) :

| Classe | Transactions de test | Couverture observée | IC 95 % | Cible | p (couverture trop basse) | Compatible avec la garantie |
|---|---|---|---|---|---|---|
| légitimes | 56 651 | 99,82 % | [99,78 % ; 99,85 %] | 99,8 % | 0,730 | oui |
| fraudes | 95 | 63,16 % | [52,64 % ; 72,83 %] | 75,0 % | 0,032 | **non** |

**Lecture** : pour la classe « fraudes », la couverture observée (63,2 %) est inférieure à la cible (75,0 %) avec une probabilité de 0,032 d'observer un tel écart si la garantie tient : écart notable, rapporté tel quel sans réajuster alpha.

![Courbe de fiabilité sur le lot de calibration](artifacts/uncertainty/fig_calibration.png)

![Compromis charge de revue / erreurs évitées](artifacts/uncertainty/fig_compromis.png)

![Grille des couples alpha](artifacts/uncertainty/fig_grille_alpha.png)

**Limites** : très peu d'erreurs de référence (29 sur le lot de test) : tous les pourcentages ont de larges intervalles de confiance. Le modèle ne voit pas une partie des fraudes (score proche de 0) : aucune abstention ne peut les rattraper. La garantie de couverture suppose l'échangeabilité entre le lot de calibration et les données de production : une dérive des données l'invalide. Le choix de alpha a été fait sur le lot de calibration parmi 64 couples (léger optimisme, d'où la validation unique sur le lot de test). L'intervalle fourni dans le contrat de l'API est un intervalle de confiance de la fréquence réelle de fraude par tranche de score, et non un intervalle conforme de la probabilité.

## 6. Modèle champion livré (P2.7)

**Version fraud-xgboost-1.0.0** : XGBoost (réglages par défaut) dans un sklearn Pipeline : log1p(Amount) + StandardScaler + classifieur. Entraîné sur le lot d'entraînement. Livré à P3 dans `artifacts/champion/` avec sa description, son schéma de features, ses seuils d'incertitude, des cas de test, trois transactions de démonstration, les versions exactes des bibliothèques et des sommes de contrôle.

**Performance sur le lot de test** (95 fraudes sur 56 746 transactions ; intervalles de confiance bootstrap stratifiés) :

| Métrique | Probabilités brutes | Probabilités calibrées (livrées) |
|---|---|---|
| PR-AUC | 0,8241 [0,7474 ; 0,8912] | 0,8241 [0,7474 ; 0,8912] |
| ROC-AUC | 0,9685 [0,9438 ; 0,9893] | 0,9685 [0,9438 ; 0,9893] |
| F1 (seuil 0,5) | 0,8242 [0,7451 ; 0,8824] | 0,8242 [0,7451 ; 0,8824] |
| MCC (seuil 0,5) | 0,8336 [0,7676 ; 0,8884] | 0,8336 [0,7676 ; 0,8884] |
| Précision | 0,9714 [0,9290 ; 1,0000] | 0,9714 [0,9290 ; 1,0000] |
| Rappel | 0,7158 [0,6105 ; 0,8000] | 0,7158 [0,6105 ; 0,8000] |
| Brier | 0,000470 [0,000333 ; 0,000645] | 0,000462 [0,000331 ; 0,000634] |

Matrice de confusion au seuil 0,5 (probabilités calibrées) : 68 fraudes détectées, 27 manquées, 2 fausses alertes, 56 649 légitimes correctement écartées. La calibration de Platt conserve l'ordre des scores : les métriques d'ordre (ROC-AUC, PR-AUC) sont inchangées.

**Latence d'une prédiction** (une transaction à la fois, hors réseau) : modèle seul, médiane 17,9 ms, p95 21,6 ms ; avec calibration et incertitude, médiane 18,0 ms, p95 21,7 ms (objectif : p95 < 120 ms).

**Versions de production** : Python 3.11.9, scikit-learn 1.9.1, XGBoost 3.2.0, NumPy 2.4.3, pandas 2.3.3, SciPy 1.17.1, joblib 1.6.0. Le serving doit installer exactement ces versions ; le script `artifacts/champion/verify_package.py` le contrôle.

![Courbe précision-rappel sur le lot de test](artifacts/champion_report/fig_pr_curve_test.png)

## 7. Projections PCA, t-SNE et UMAP (P2.8)

**Objectif** : fournir au frontend les coordonnées en 2D et 3D de 8 000 transactions, colorées comme le fera le service (légitime / fraude / revue). Ces méthodes sont **non supervisées** : elles ne voient jamais les étiquettes, qui ne servent qu'à colorer ; elles **visualisent**, elles ne décident jamais.

**Échantillon** : transactions du lot de test, contenant **toutes** les fraudes et **tous** les cas envoyés en revue, plus des légitimes tirées au hasard. Il est **enrichi en cas rares** (1,2 % de fraudes contre 0,17 % en réalité) : les proportions de la carte ne sont pas celles de la production.

**Fidélité** (trustworthiness : les voisins de la carte le sont-ils aussi dans l'espace d'origine ? 1 = parfait) :

| Projection | Trustworthiness (k=10) | Variance expliquée (PCA) |
|---|---|---|
| PCA 2D | 0,620 | 0,281 |
| PCA 3D | 0,651 | 0,330 |
| t-SNE 2D | 0,935 | — |
| t-SNE 3D | 0,946 | — |
| UMAP 2D | 0,919 | — |
| UMAP 3D | 0,935 | — |

**Part de vraies fraudes parmi les 15 plus proches voisins**, selon le groupe du point et l'espace de calcul. Ce test chiffré vérifie que les cartes ne déforment pas la structure ; les valeurs absolues sont plus élevées qu'en production (échantillon enrichi), seule la comparaison entre groupes a un sens :

| Groupe | espace d'origine | PCA 2D | t-SNE 2D | UMAP 2D |
|---|---|---|---|---|
| légitimes approuvées | 0,2 % | 0,3 % | 0,2 % | 0,3 % |
| incertaines (revue) | 18,3 % | 17,1 % | 18,0 % | 19,6 % |
| fraudes bloquées | 80,3 % | 90,0 % | 83,3 % | 83,2 % |

![Projections 2D](artifacts/projections/fig_projections_2d.png)

![UMAP 3D, deux angles de vue](artifacts/projections/fig_umap_3d.png)

**Mises en garde** : Méthodes non supervisées : visualisation uniquement. Distances, tailles et formes des amas (t-SNE, UMAP) non interprétables. Échantillon enrichi en cas rares. UMAP et t-SNE dépendent de la graine et des réglages.

## 8. Explicabilité (P2.9)

**Méthode** : valeurs SHAP **exactes** (TreeSHAP calculé par XGBoost), vérifiées par additivité : valeur de base + somme des contributions = score du modèle. Les contributions sont exprimées en **log-odds calibrés** ; un +1 multiplie les cotes de fraude par environ 2,7.

**Avertissement essentiel** : les variables V1 à V28 sont des composantes **anonymisées**. SHAP décrit **comment le modèle arrive à son score**, pas **pourquoi** une transaction est frauduleuse : ce n'est pas une cause métier. L'interface affiche donc des libellés génériques (décision ADR-003).

**Importance globale** (moyenne de la valeur absolue des contributions, lot de test, 56 746 transactions) :

| Variable | Importance moyenne | Part | Sur les vraies fraudes | Sur les incertaines | Sur les légitimes approuvées |
|---|---|---|---|---|---|
| V4 | 1,070 | 14,4 % | 1,525 | 1,364 | 1,069 |
| V14 | 0,910 | 12,2 % | 6,173 | 2,431 | 0,899 |
| V12 | 0,418 | 5,6 % | 0,755 | 0,465 | 0,417 |
| V10 | 0,379 | 5,1 % | 1,033 | 0,645 | 0,377 |
| V3 | 0,322 | 4,3 % | 0,308 | 0,244 | 0,323 |
| V20 | 0,315 | 4,2 % | 0,285 | 0,347 | 0,315 |
| V19 | 0,289 | 3,9 % | 0,199 | 0,279 | 0,289 |
| V11 | 0,280 | 3,8 % | 0,229 | 0,258 | 0,280 |
| V8 | 0,274 | 3,7 % | 0,865 | 0,652 | 0,272 |
| V15 | 0,241 | 3,2 % | 0,218 | 0,318 | 0,241 |

**Cohérence avec d'autres méthodes** : recouvrement du top 5 avec l'importance par permutation : 2/5 (Spearman 0,58) ; avec le gain XGBoost : 2/5 (Spearman 0,37). Un accord partiel est normal (méthodes différentes, variables corrélées qui se partagent le crédit) : seules les variables présentes dans le top des trois méthodes sont à citer avec confiance.

Pour les 123 transactions de la file de revue, la première variable est **V4** (58, soit 47 %) et **V14** (46, soit 37 %) : le premier facteur renseigne donc peu ; l'information propre à chaque transaction se lit dans les facteurs suivants. Le serving calcule la même explication pour toute transaction envoyée en revue (`explain_reference.py`), aux formats gelés `shap_factors` et `factors`.

![Importance globale des variables et nuage SHAP](artifacts/explainability/fig_shap_global.png)

![Explication des trois transactions de démonstration](artifacts/explainability/fig_shap_demo.png)

## 9. Analyse d'erreurs (P2.10)

> Analyse **a posteriori** sur le lot de test : elle sert à comprendre et documenter, jamais à régler le modèle. Avec 29 erreurs seulement, les constats sont exploratoires.

**Flux des décisions** selon la vraie classe :

| Classe | Décision | Transactions | Part (IC 95 %) |
|---|---|---|---|
| fraudes | approuvées | 15 | 15,8 % [9,1 % ; 24,7 %] |
| fraudes | en revue | 20 | 21,1 % [13,4 % ; 30,6 %] |
| fraudes | bloquées | 60 | 63,2 % [52,6 % ; 72,8 %] |
| légitimes | approuvées | 56 547 | 99,82 % [99,78 % ; 99,85 %] |
| légitimes | en revue | 103 | 0,182 % [0,148 % ; 0,220 %] |
| légitimes | bloquées | 1 | 0,002 % [0,000 % ; 0,010 %] |

Le système commet **16 erreurs automatiques** (15 fraudes approuvées et 1 légitime bloquée) contre 29 pour le modèle sans abstention. Charge de l'analyste : 123 transactions en revue, dont 20 vraies fraudes (16 %, IC 95 % 10 % - 24 %).

**Pourquoi des fraudes passent.** Parmi les 15 fraudes approuvées par le service, 16 variables diffèrent significativement des fraudes bloquées (Holm < 0,05) contre 1 pour les légitimes : elles ressemblent donc davantage aux légitimes qu’aux fraudes détectées sur les variables les plus utilisées par le modèle, ce qui limite ce qu’un réglage de seuil peut rattraper. Ce constat décrit le modèle, pas la fraude en général.

**Valeur médiane des variables les plus influentes, par groupe** (les fraudes « non vues » se confondent-elles avec les légitimes ?) :

| Groupe | V4 | V14 | V12 | V10 |
|---|---|---|---|---|
| légitimes | -0,03 | 0,06 | 0,14 | -0,09 |
| fraudes bloquées | 5,19 | -7,18 | -6,16 | -5,31 |
| fraudes en revue | 3,17 | -4,04 | -3,75 | -2,94 |
| fraudes approuvées (non vues) | 1,06 | -0,01 | -0,05 | -0,05 |

**Incertitude → taux d'erreur** (taux d'erreur du modèle sans abstention selon le score d'incertitude ; au-dessus de 0,5, la transaction est incertaine) :

| Score d'incertitude | Transactions | Erreurs | Taux d'erreur | IC 95 % | Incertain |
|---|---|---|---|---|---|
| [0 ; 0,05] | 23 855 | 2 | 0,008 % | [0,001 % ; 0,030 %] | non |
| ]0,05 ; 0,25] | 29 175 | 8 | 0,027 % | [0,012 % ; 0,054 %] | non |
| ]0,25 ; 0,5] | 3 593 | 6 | 0,167 % | [0,061 % ; 0,363 %] | non |
| ]0,5 ; 0,7] | 81 | 2 | 2,469 % | [0,300 % ; 8,636 %] | oui |
| ]0,7 ; 0,9] | 32 | 8 | 25,000 % | [11,462 % ; 43,405 %] | oui |
| ]0,9 ; 1] | 10 | 3 | 30,000 % | [6,674 % ; 65,245 %] | oui |

AUC du score d'incertitude pour repérer les erreurs : 0,895 [0,823 ; 0,956]. Les dernières tranches contiennent très peu de transactions : leur ordre exact n'est pas fiable ; le point à retenir est la rupture entre transactions certaines et incertaines.

**Apport par rapport à un score naïf** (`1 − |2p − 1|`) : différence d'AUC -0,001 [-0,004 ; 0,000]. Aucune différence démontrée pour repérer les erreurs : l’apport du conformal est la **garantie de couverture par classe** et une règle de revue explicite, pas un pouvoir de repérage supérieur.

**Erreurs captées à charge de revue égale** (sur 29 erreurs du modèle) :

| Taux de revue | Score conforme | Score naïf |
|---|---|---|
| 0,05 % | 10 | 9 |
| 0,10 % | 12 | 11 |
| 0,22 % | 13 | 13 |
| 0,50 % | 14 | 15 |
| 1,00 % | 16 | 17 |
| 1,70 % | 16 | 17 |
| 5,00 % | 19 | 19 |

**Calibration** : Brier 0,000462 (calibré) contre 0,000470 (brut).

![Flux des décisions selon la vraie classe](artifacts/error_analysis/fig_flux_decisions.png)

![Profil des fraudes non vues](artifacts/error_analysis/fig_profils_fraudes.png)

![Taux d'erreur selon le score d'incertitude](artifacts/error_analysis/fig_incertitude_vs_erreur.png)

![Erreurs captées à charge de revue égale](artifacts/error_analysis/fig_capture_erreurs.png)

![Calibration sur le lot de test](artifacts/error_analysis/fig_calibration_test.png)

## 10. Limites et honnêteté scientifique

- **Peu de fraudes** : le lot de test contient 95 fraudes ; tous les intervalles de confiance sont larges et les pourcentages fragiles.
- **Variables anonymisées** : V1 à V28 n'ont pas de sens métier ; les explications décrivent le modèle, pas la fraude.
- **Données d'un seul jeu public** (deux jours de transactions, 2013) : aucune garantie de généralisation à une autre banque ou à une autre période ; la garantie de couverture suppose que la production soit statistiquement comparable au lot de calibration (une dérive des données invalide cette hypothèse et impose de recalibrer).
- **Hyperparamètres par défaut** : pas de réglage fin des modèles.
- **Lot de test** : utilisé une seule fois pour la validation (P2.6) ; les analyses suivantes (P2.7 à P2.10) le lisent à titre descriptif, sans rien régler.
- **Plis non indépendants** en validation croisée répétée : les p-values de Wilcoxon sont légèrement optimistes ; la correction de Nadeau-Bengio est fournie à titre de contrôle.
- **Échantillon des projections enrichi** en cas rares ; distances et tailles d'amas de t-SNE et UMAP non interprétables.
- **Couverture observée sous la cible** : pour la classe « fraudes », 63,2 % observés contre 75,0 % visés (p = 0,032, seulement 95 transactions de test). Cet écart est rapporté tel quel : alpha n'a pas été réajusté après lecture du test.

## 11. Reproduire les résultats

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

## 12. Glossaire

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
