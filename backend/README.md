# Backend Microservices — Profil 1 (Lead Backend)

> **Propriétaire exclusif** : Profil 1 (Lead Backend & Microservices Spring Boot)  
> **Tâches couvertes** : T1 (Architecture Microservices FinTech, P1.1 → P1.12)  
> **Stack** : Java 17, Spring Boot 3.3+, Spring Cloud Gateway 2023, Spring Security (JWT), Spring Data JPA, PostgreSQL / H2, Resilience4j, Micrometer Prometheus

---

## 1. Modules & Ports Réseau

| Module | Port | Rôle |
|---|---:|---|
| `api-gateway` | `8080` | Point d'entrée unique, routage `/api/v1/**` & `/ws/**`, validation JWT, propagation `X-User-Id`/`X-User-Role`, CORS |
| `auth-service` | `8081` | Authentification, RBAC 4 rôles, JWT Access Token (1h) + Refresh Token (7j) |
| `customer-service` | `8082` | Référentiels clients, comptes bancaires et seeding démo (`CUST-10428..10431`) |
| `transaction-service`| `8083` | Ingestion `PENDING`, simulateur synchrone, file `human-review` enrichie, KPIs, Health agrégé, Analytics P2 |
| `risk-service` | `8084` | Orchestrateur de risque (§4.1), client FastAPI `/predict` + `/explain` avec Resilience4j (800ms, Circuit Breaker) |
| `notification-service`| `8085` | Diffusion temps réel WebSocket (`/ws/tx` et `/ws/tx/sockjs`) |
| `audit-service` | `8086` | Journal immuable à hash chaîné SHA-256 + endpoint `/api/v1/audit/verify` |

---

## 2. Endpoints Exposés via l'API Gateway (`http://localhost:8080`)

### Authentification (`/api/v1/auth/**` — public)
- `POST /api/v1/auth/login` → `{ token, refresh_token, role, name, email, organization, expires_in }` (champs à plat)
- `POST /api/v1/auth/refresh` → `{ refresh_token }` → renouvelle le couple Access/Refresh Token
- `GET /api/v1/auth/validate?token=...`

### Transactions & Human-in-the-Loop (`/api/v1/transactions/**` — JWT requis)
- `POST /api/v1/transactions` → Enregistre en `PENDING` (`202 Accepted`) et déclenche l'évaluation asynchrone
- `GET /api/v1/transactions?status=...&decision=...&limit=50` → Supporte `?status=PENDING|EVALUATED` et `?status=HUMAN_REVIEW|APPROVED|BLOCKED`
- `GET /api/v1/transactions/{id}`
- `POST /api/v1/transactions/simulate` → Scénarios démo synchrones (`normal`, `fraud`, `uncertain`)
- `GET /api/v1/transactions/human-review` → File enrichie (`client`, `transaction`, `model_evaluation`, `shap_factors`, SLA) triée par incertitude décroissante (`docs/contracts/human-review-contract.json`)
- `POST /api/v1/transactions/{id}/review` → `{ decision: "APPROVED"|"REJECTED"|"ESCALATED", comment }` → `{ status: "SUCCESS", tx_id, final_decision, audit_id }`

### Supervision, ML Analytics & Audit (JWT requis)
- `GET /api/v1/dashboard/kpis` → Indicateurs 24h agrégés
- `GET /api/v1/system/health` → État agrégé des 7 services
- `GET /api/v1/analytics/umap?method=umap|tsne|pca&dimensions=2|3` → Artefacts P2.8
- `GET /api/v1/analytics/benchmark` → Résultats statistiques P2.5 (`stat_validation.json`)
- `GET /api/v1/analytics/shap-global` → Importance globale SHAP P2.9
- `GET /api/v1/analytics/uncertainty` → Paramètres & performances MAPIE P2.6
- `GET /api/v1/audit/{txId}`, `GET /api/v1/audit/recent`, `GET /api/v1/audit/verify`

### Temps Réel WebSocket (`/ws/**` — public pour éviter le JWT en query string)
- `ws://localhost:8080/ws/tx` (ou `/ws/tx/sockjs`) → Événements `TX_DECIDED`, `QUEUE_UPDATED`, `POD_EVENT` (`docs/contracts/websocket-events.json`)

---

## 3. Matrice RBAC (4 Rôles)

| Rôle | Compte Démo | Accès UI Recommandé |
|---|---|---|
| `ANALYST` | `amina@bank-fintech.com` | Dashboard (lecture), Human Review Queue, Simulateur |
| `RISK_OPS` | `karim@bank-fintech.com` | Dashboard, Human Review Queue, ML Analytics, Simulateur |
| `DEV` | `sofia@bank-fintech.com` / `yanis@bank-fintech.com` | ML Analytics, System Health, Simulateur |
| `ADMIN` | `mehdi@bank-fintech.com` | Accès total (toutes les pages + Audit) |

---

## 4. Compilation & Tests Unitaires

Depuis le dossier `backend/` :
```bash
# Compiler tous les modules et les tests
./mvnw test-compile

# Exécuter l'ensemble des tests unitaires JUnit 5
./mvnw test
```

---

## 5. Variables d'Environnement (Docker / Kubernetes)

- Base PostgreSQL : `SPRING_DATASOURCE_URL`, `SPRING_DATASOURCE_USERNAME`, `SPRING_DATASOURCE_PASSWORD`
- Sécurité JWT : `JWT_SECRET` (partagé entre `auth-service` et `api-gateway`)
- URLs inter-services : `AUTH_SERVICE_URL`, `CUSTOMER_SERVICE_URL`, `TRANSACTION_SERVICE_URL`, `RISK_SERVICE_URL`, `NOTIFICATION_SERVICE_URL`, `AUDIT_SERVICE_URL`, `ML_SERVICE_URL`
- Artefacts P2 : `ANALYTICS_ARTIFACTS_DIR` (défaut : `../ml-research/artifacts`)
- Observabilité SRE : `/actuator/prometheus`, `/actuator/health/liveness`, `/actuator/health/readiness` exposés sur tous les services.
