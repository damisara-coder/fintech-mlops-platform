# SentinelRisk — Guide du développeur frontend (P4)

> Complète `README.md` (spécification du module) et `MOCKS.md` (jeux de données de référence) de ce dossier. Ce guide décrit ce qui a été réellement construit : lancement, comptes de test, API, tests, Docker. Les mocks du faux backend sont décrits dans [`MOCKS_MSW.md`](./MOCKS_MSW.md).

Interface React / TypeScript de la plateforme FinTech MLOps de détection de fraude SentinelRisk : Dashboard, Human Review Queue, simulateur de paiement, ML Analytics et System Health.

Stack : React 19, Vite 8, TypeScript, React Router 6, TanStack Query, Recharts, Plotly (UMAP), Sonner, Axios, Lucide. Faux backend : MSW. Tests : Vitest + Testing Library.

## 1. Prérequis

- Node.js 20.19+ et npm 10+
- Pour l'intégration réelle : la Gateway Spring Boot sur `http://localhost:8080` (sinon, le mode simulé MSW suffit)

## 2. Installation et lancement

```bash
cd frontend
npm install
cp .env.example .env      # PowerShell : Copy-Item .env.example .env
npm run dev
```

Ouvrir http://localhost:5173.

## 3. Comptes de démonstration (mode simulé)

Les comptes du service d'authentification (le vrai `auth-service` n'en vérifie pas le mot de passe : n'importe quel mot de passe non vide convient) :

| Compte | Rôle | Page d'accueil |
|--------|------|----------------|
| `amina@bank-fintech.com` | ANALYST | `/review` |
| `karim@bank-fintech.com` | RISK_OPS | `/dashboard` |
| `sofia@bank-fintech.com` ou `yanis@bank-fintech.com` | DEV | `/analytics` |
| `mehdi@bank-fintech.com` | ADMIN | `/health` |

Anciens comptes de démonstration, toujours acceptés par le faux backend (mot de passe `sentinelrisk`, ce qui permet de tester l'erreur « Identifiants invalides ») : `analyst@`, `riskops@`, `dev@`, `admin@sentinelrisk.ma`.

Le jeton d'accès et le refresh token restent **en mémoire uniquement** : un rechargement de page (F5) ramène au login, puis à la page demandée.

## 4. Écrans et droits d'accès

| Page | ANALYST | RISK_OPS | DEV | ADMIN |
|------|:-------:|:--------:|:---:|:-----:|
| Dashboard (`/dashboard`) | ✓ (lecture du flux) | ✓ | | ✓ |
| Human Review (`/review`) | ✓ | ✓ | | ✓ |
| Payment Simulator (`/simulator`) | ✓ | ✓ | ✓ | ✓ |
| ML Analytics (`/analytics`) | | ✓ | ✓ | ✓ |
| System Health (`/health`) | | | ✓ | ✓ |

Matrice validée par P1 (26/12/2026), avec l'ajout recommandé de l'ANALYST sur le Dashboard. Elle est définie en un seul endroit : `src/auth/roles.ts`. Le contrôle côté interface ne remplace pas l'autorisation côté Gateway.

Une page interdite renvoie vers la page d'accueil du rôle avec le message « Accès refusé ».

## 5. Mode simulé (MSW)

Par défaut (`VITE_USE_MOCKS` différent de `false`), un faux backend MSW répond à toutes les routes de l'API. Les routes, comptes et astuces de test sont décrits dans [`MOCKS_MSW.md`](./MOCKS_MSW.md). Les écrans le signalent (« Données simulées », « Données de démonstration »). Ne jamais présenter ces valeurs comme des résultats réels.

## 6. Variables d'environnement

Voir `.env.example` :

| Variable | Rôle |
|----------|------|
| `VITE_API_URL` | URL de la Gateway en local (`http://localhost:8080`). Mettre `/` pour appeler le même domaine que la page (derrière l'Ingress Kubernetes) |
| `VITE_WS_URL` | WebSocket du Live Feed : URL complète (`ws://localhost:8080/ws/tx`) ou chemin (`/ws/tx`, adresse alors construite sur le domaine de la page) |
| `VITE_USE_MOCKS` | `true` : faux backend MSW ; `false` : vrai backend |
| `VITE_GRAFANA_URL` | URL externe de Grafana (bouton « Open Grafana ») |

Les variables `VITE_*` sont **intégrées au build** : il faut reconstruire l'image après toute modification.

## 7. Scripts et tests

```bash
npm run dev      # serveur de développement
npm run build    # vérification TypeScript + build de production
npm run lint     # ESLint
npm test         # 43 tests Vitest
```

Les tests couvrent : renouvellement du jeton (401 → refresh → requête rejouée), Human Review (retrait immédiat de la ligne et retour en arrière si le serveur échoue, commentaire obligatoire pour escalader), Live Feed (LIVE, 8 lignes maximum sans doublon, bascule en POLLING), routes par rôle, bannière de panne, ErrorBoundary, lecture des exports ML.

## 8. API (contrat `docs/contracts/`, spécification OpenAPI v1.2.0)

Toutes les routes passent par la **Gateway Spring Cloud** (`api-gateway`, port 8080), qui vérifie le JWT. Le WebSocket `/ws/tx` est public côté Gateway (pas de jeton) et servi par `notification-service`.

| Usage | Route |
|-------|-------|
| Connexion / renouvellement | `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh` (`{ refresh_token }`) |
| KPI du Dashboard | `GET /api/v1/dashboard/kpis` |
| Flux récent (secours du Live Feed) | `GET /api/v1/transactions?limit=N` |
| File Human Review (triée par incertitude) | `GET /api/v1/transactions/human-review` |
| Décision humaine | `POST /api/v1/transactions/{id}/review` (`APPROVED` / `REJECTED` / `ESCALATED` + `comment`) |
| Simulateur | `POST /api/v1/transactions/simulate` (`scenario`, `amount`, `currency`, `country`, `merchant_category`, `features`) |
| Santé du système | `GET /api/v1/system/health` |
| ML Analytics (exports de P2) | `GET /api/v1/analytics/{umap,benchmark,shap-global,uncertainty}` |
| Live Feed | WebSocket `/ws/tx` : événements `TX_DECIDED`, `QUEUE_UPDATED`, `POD_EVENT` |

Conversions faites par le frontend (`src/api/adapters.ts`) :
- le contrat de santé ne donne pas de statut global : il est **déduit des pods** (tous prêts = UP, au moins un pas prêt = DEGRADED, aucun prêt = DOWN) ;
- le contrat du KPI ne donne ni tendance ni répartition : les graphiques du Dashboard sont construits à partir des transactions **reçues pendant la session** (et l'écran le dit) ;
- `GET /api/v1/transactions` renvoie en réalité l'entité du service en camelCase, alors que le contrat est en snake_case : les deux sont acceptés ;
- les contributions SHAP sont signées d'après leur `type` (`fraud_risk` vers la fraude, `safe` vers le légitime) et exprimées en log-odds.

Règles du contrat d'incertitude (P2) respectées à l'affichage : l'`interval` est présenté comme « fréquence réelle de fraude parmi les transactions de score comparable », jamais comme un intervalle de confiance sur le score ; ce sont les valeurs **mesurées** qui sont affichées, pas les cibles.

### Tester contre la vraie Gateway

La Gateway n'autorise que les origines `localhost:5173`, `:3000` et `:80` (CORS). En développement, le proxy de `vite.config.ts` évite ce blocage : mettre dans `.env`

```
VITE_USE_MOCKS=false
VITE_API_URL=/
VITE_WS_URL=/ws/tx
```

puis lancer `npm run dev` (port 5173) avec la plateforme démarrée sur `localhost:8080`.

## 9. ML Analytics : exports de P2

La page lit les exports de P2 (`ml-research/artifacts/`) **par l'API** (JWT requis) :

| Route | Fichier de P2 | Utilisé pour |
|-------|---------------|--------------|
| `GET /api/v1/analytics/benchmark` | `stat_validation.json` | Benchmark (moyenne ± écart-type, protocole 10×5), validation statistique (Friedman, Wilcoxon, Holm), champion, latence p95 |
| `GET /api/v1/analytics/uncertainty` | `uncertainty.json` | Cartes du haut et panneau Incertitude (valeurs **mesurées** du lot de test) |
| `GET /api/v1/analytics/shap-global` | `shap_global.json` | SHAP global (log-odds) |
| `GET /api/v1/analytics/umap?method=umap\|tsne\|pca&dimensions=2\|3` | `projection_{méthode}_{n}d.json` | Projection 2D / 3D (8 000 points) |

Restent lus en fichiers statiques de `public/analytics/` (pas d'endpoint) : `manifest.json` (`"real"` ou `"demo"` par source), `projections/projections_index.json` (échantillonnage, mises en garde) et `figures/*.png` (calibration, erreur selon l'incertitude). En mode simulé, le faux backend renvoie les mêmes fichiers.

Si l'artefact n'est pas monté côté serveur (c'est le cas de l'image actuelle du `transaction-service`, qui ne contient pas `ml-research/artifacts`), l'API répond `200` avec `{ "notice": "…" }` : le frontend se rabat alors sur la **copie statique** de `public/analytics/` (mêmes fichiers de P2, signalé dans la console du navigateur). L'écran n'affiche « non fourni » que si l'API et la copie statique échouent toutes les deux. Tant qu'une source est `"demo"` dans le manifest, la page affiche « Données de démonstration » et ne désigne aucun champion.

Le benchmark vient de `stat_validation.json` (validation croisée répétée 10×5), les mêmes données que les tests statistiques. Le fichier `summary_cv.csv` (validation 5×1, protocole différent) n'est volontairement pas utilisé.

Règles de P2 respectées : valeurs **mesurées** (jamais les cibles ; couverture des fraudes « 75 % visés, 63 % observés »), échantillon des projections signalé comme enrichi, aucune interprétation des distances t-SNE / UMAP. Plotly (2D ≈ 1,4 Mo, 3D ≈ 1,7 Mo) n'est téléchargé qu'à l'affichage de la projection.

## 10. Docker

### Build de l'image

Image de production (vrai backend, `VITE_USE_MOCKS=false` par défaut) :

```bash
docker build -t sentinelrisk-frontend .
```

Image de démonstration (faux backend MSW, utilisable sans Gateway) :

```bash
docker build -t sentinelrisk-frontend --build-arg VITE_USE_MOCKS=true .
```

### Lancer le conteneur

```bash
docker run -d --name sentinelrisk-frontend -p 8082:80 sentinelrisk-frontend
```

L'application est disponible sur http://localhost:8082.

Pour mettre à jour un conteneur existant : `npm run build`, rebuild de l'image, puis

```bash
docker rm -f sentinelrisk-frontend
docker run -d --name sentinelrisk-frontend -p 8082:80 sentinelrisk-frontend
```

### Vérifications

| Test | URL / commande | Résultat attendu |
|------|----------------|------------------|
| Page de login | http://localhost:8082 | La page de connexion s'affiche |
| Health check | http://localhost:8082/healthz | Réponse `ok` (probes Kubernetes) |
| Routage SPA | F5 sur une sous-page (ex. `/dashboard`) | La page se recharge, pas de 404 |

### Déploiement Kubernetes (P5, confirmé le 07/12/2026)

- Service : `frontend`, port `80` (`targetPort: 80`), namespace `fintech`
- Image : `fintech-frontend:latest`, chargée dans Kind avec `kind load docker-image fintech-frontend:latest --name fintech` et `imagePullPolicy: IfNotPresent`
- Endpoint de santé : `/healthz` (liveness et readiness probes)
- Ingress : `/` → `frontend:80` (en dernier, fallback SPA) ; `/api` et `/ws` → `api-gateway:8080` (la Gateway existe dans `backend/api-gateway`)
- Tout passe par le même domaine : l'image se construit avec des chemins relatifs :

```bash
docker build -t fintech-frontend:latest \
  --build-arg VITE_USE_MOCKS=false \
  --build-arg VITE_API_URL=/ \
  --build-arg VITE_WS_URL=/ws/tx \
  --build-arg VITE_GRAFANA_URL=http://localhost:3000 .
```

- Le port 8082 n'est qu'un port local de test ; dans le cluster, le conteneur écoute sur le port 80.
- Grafana : `http://localhost:3000` (port-forward) en local Kind.

## 11. À valider avec l'équipe

- P1 (répondu le 26/12) : Gateway `api-gateway:8080`, WebSocket `/ws/tx` public, routes de revue et de simulation confirmées, endpoints `/api/v1/analytics/*` disponibles, matrice des rôles validée. Reste : le contrat OpenAPI décrit `GET /api/v1/transactions` en snake_case alors que le service renvoie l'entité en camelCase (les deux sont acceptés).
- P2 : la date de livraison des exports définitifs et le choix du modèle champion à afficher.
- P5 (répondu le 27/12) : Gateway et Ingress corrigés (`/api` et `/ws` vers `api-gateway:8080`, `/` vers `frontend:80`), ml-service champion en service. Reste : build et déploiement de l'image frontend après la fusion de la PR.
- P1 / P5 : monter `ml-research/artifacts` dans le conteneur du `transaction-service` (ou l'accepter tel quel : le frontend utilise sa copie statique).

## 12. Limites connues

- L'autorisation par rôle est appliquée dans l'interface ; elle doit aussi l'être côté Gateway.
- En mode simulé, les décisions de revue ne créent aucun audit backend.
- System Health n'affiche pas encore CPU/mémoire, événements HPA ni Model Registry (pas de source) : « — » signifie « non fourni ».
- Calibration, courbe incertitude → erreur et tests statistiques de ML Analytics attendent les exports de P2.

## 13. Écarts par rapport au plan initial

Le `frontend/README.md` d'origine (plan de la semaine 1) prévoyait une structure et une stack légèrement différentes. Ce qui a changé :

| Plan initial | Réalisé |
|--------------|---------|
| React 18 | React 19, Vite 8 |
| shadcn/ui | Non utilisé : composants maison (`src/components/`) et feuille de style `src/App.css` (Tailwind 4 est installé via le plugin Vite) |
| `pages/`, `services/`, `types/` | `src/screens/`, `src/api/` (appels, contrats, adaptateurs), `src/auth/`, `src/hooks/`, `src/types.ts` |
| Redirection automatique sur 401 | Renouvellement silencieux du jeton (refresh), puis retour au login si le refresh échoue |
| Distribution du risque 24 h | Le contrat de KPI ne fournit ni tendance ni répartition : les graphiques du Dashboard utilisent les transactions reçues pendant la session |
| Statut des pods, logs HPA, état de MLflow | Pods et événements HPA (contrat `system/health`) ; pas d'état du Model Registry : aucune source exposée |
| `MOCKS.md` = jeux de données à copier | `MOCKS.md` décrit le faux backend MSW réellement implémenté (`src/mocks/handlers.ts`) |
