# ADR-002 — Addendum : réglage mesuré de la quantification d'incertitude (P2.6)

## Statut
Proposé par le Profil 2. À valider avec P1 (risk-service) et P3 (serving).

## Décision mesurée
- Conformal **à classe conditionnelle** (Mondrian) avec MAPIE : alpha_légitime = 0.002, alpha_fraude = 0.25.
  Un alpha unique de 0,05 est inutilisable : la couverture des fraudes s'effondre (voir notebook P2_6, section 5).
- Calibration des probabilités : **platt**.
- La règle du risk-service (p >= 0,90 bloqué, p <= 0,50 approuvé, sinon revue) est **conservée** ; `is_uncertain` s'y ajoute.

## Résultats (lot de test, évalué une seule fois)
- Transactions envoyées en revue : **0.22%** du volume (123 sur 56746).
- Erreurs du modèle sans abstention : 29 ; **évitées** par la revue : 13 (45%, IC 95 % 26% - 64%).
- Fraudes approuvées automatiquement (score trop bas) : 15 sur 95.
- Couverture observée : légitimes 99.82%, fraudes 63.2% [IC 95 % : 53% - 73%] pour une cible de >= 75%. Probabilité d'observer une couverture des fraudes aussi basse si la garantie tient : p = 0.032 (écart notable, à rapporter tel quel ; seulement 95 fraudes de test et 94 de calibration).

## Correction par rapport à la version initiale
Les chiffres « 1,7 % du volume » et « 38 % des erreurs » étaient des cibles de conception. Les valeurs ci-dessus sont les valeurs **mesurées** et remplacent les cibles dans le README et la soutenance.

## Limites
Très peu d'erreurs de référence (29 sur le test) : intervalles de confiance larges. Une partie des fraudes reste invisible au modèle.
