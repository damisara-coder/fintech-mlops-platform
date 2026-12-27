# MOCKS_MSW — Faux backend du frontend (P4)

> Ne remplace pas `MOCKS.md` (jeux de données de référence de l'équipe) : décrit l'implémentation du faux backend MSW du frontend.

## Statut

Tant que `VITE_USE_MOCKS` n'est pas `false`, le frontend utilise un **faux backend** (MSW) et des données de démonstration. Ce ne sont ni des résultats d'un backend réel, ni d'un entraînement ML réel. Les écrans l'indiquent (bannières « Données simulées » / « Données de démonstration », pastilles MOCK DATA).

## Où sont les mocks

| Fichier | Rôle |
|---------|------|
| `src/mocks/handlers.ts` | Toutes les routes simulées, comptes de test, pannes simulées, événements WebSocket |
| `src/mocks/browser.ts` | Démarrage du service worker MSW |
| `public/mockServiceWorker.js` | Fichier généré par MSW (ne pas modifier) |
| `src/data/demoTransactions.ts` | Les 3 transactions réelles de P2 (features, sorties attendues) rejouées par le simulateur |
| `src/data/mockReview.ts` | File Human Review : probabilités, incertitudes et SHAP réels de P2 ; clients et montants fictifs |
| `public/analytics/` | **Vrais exports de P2**, renvoyés par le faux backend sur `/api/v1/analytics/*` (ce ne sont plus des données de démonstration ; `manifest.json` les déclare `"real"`). Repasser une source à `"demo"` affiche à nouveau la bannière de démonstration |

Le démarrage de MSW se fait dans `src/main.tsx`, sauf si `VITE_USE_MOCKS=false`.

## Routes simulées (contrat `docs/contracts/openapi-spec.yaml` v1.2.0)

| Route | Simulation |
|-------|------------|
| `POST /api/v1/auth/login` | Comptes `*@bank-fintech.com` (tout mot de passe) et anciens comptes `*@sentinelrisk.ma` (mot de passe `sentinelrisk`) |
| `POST /api/v1/auth/refresh` | Nouveau jeton, ou 401 en mode `?auth=expire-all` |
| `GET /api/v1/transactions?limit=N` | Entités du service (camelCase), alimentées par les événements du Live Feed |
| `GET /api/v1/transactions/human-review` | File triée par incertitude décroissante (6 cas réels de P2 au départ) |
| `POST /api/v1/transactions/{id}/review` | `APPROVED` / `REJECTED` / `ESCALATED` ; retire la ligne et diffuse `QUEUE_UPDATED` |
| `POST /api/v1/transactions/simulate` | `normal` / `fraud` / `uncertain` : sorties réelles mesurées par P2 ; `custom` : règle simple sur le montant |
| `GET /api/v1/dashboard/kpis` | KPI fictifs ; `human_review_queue` suit la vraie file |
| `GET /api/v1/system/health` | 12 pods fictifs, événements HPA fictifs |
| `GET /api/v1/analytics/umap`, `/benchmark`, `/shap-global`, `/uncertainty` | Renvoient les fichiers de `public/analytics/` (exports réels de P2) |
| WebSocket `/ws/tx` | `TX_DECIDED` toutes les 3 s, `QUEUE_UPDATED` quand une transaction part en revue ou est traitée |

## Astuces de test

| Pour tester… | Faire |
|--------------|-------|
| Panne du backend | Ouvrir une page avec `?backend=down` (ex. `/health?backend=down`) |
| Service dégradé | `?backend=degraded` |
| Retour à la normale | `?backend=up` |
| Jeton expiré, renouvellement réussi | `?auth=expire` |
| Jeton expiré, renouvellement refusé | `?auth=expire-all` |
| Live Feed en secours (polling) | `/dashboard?feed=polling` |
| Plantage d'écran (ErrorBoundary) | `/health?crash=1` |
| Erreur serveur sur une décision de revue | Mettre `#fail` dans le commentaire |
| Erreur serveur du simulateur | Montant `666` |

Le mode `?backend=…` reste actif jusqu'au rechargement de la page. Ces paramètres n'ont d'effet qu'en mode simulé.

## Règles

1. Ne pas présenter ces valeurs comme des résultats réels.
2. Ne pas déduire de seuils métier depuis les fixtures.
3. Les décisions humaines en mode simulé ne produisent aucun audit backend.
4. Aucune métrique n'est inventée : une valeur absente de la réponse s'affiche « — ».
5. Le modèle champion n'est mis en avant que si `public/analytics/manifest.json` déclare le benchmark `"real"`.

## Passer au vrai backend

1. Mettre `VITE_USE_MOCKS=false` (et reconstruire : les variables `VITE_*` sont figées au build).
2. Le contrat est déjà appliqué (`src/api/contracts.ts`, `src/api/adapters.ts`). Pour tester en développement contre la Gateway : `VITE_API_URL=/` et le proxy de `vite.config.ts` (voir README, section 8).
3. Les exports de P2 sont déjà dans `public/analytics/`. Pour les mettre à jour, remplacer les fichiers (mêmes noms) et laisser `manifest.json` à `"real"`.
