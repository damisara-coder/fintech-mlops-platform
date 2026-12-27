import { http, ws, HttpResponse, delay } from "msw";
import { MOCK_REVIEW_ITEMS } from "../data/mockReview";
import { DEMO_TRANSACTIONS } from "../data/demoTransactions";
import type { DashboardKpisDto, HumanReviewItemDto, SimulationResultDto, SystemHealthDto, TxDecidedEvent } from "../api/contracts";
import type { Decision, LoginResponse, SimulationPayload, UserRole } from "../types";

const MODEL_VERSION = "fraud-xgboost-1.0.0";

// Comptes du service d'authentification (auth-service ne vérifie pas le mot de passe) + anciens comptes de démonstration.
const USERS: Record<string, { name: string; role: UserRole; anyPassword: boolean }> = {
  "amina@bank-fintech.com": { name: "Amina", role: "ANALYST", anyPassword: true },
  "karim@bank-fintech.com": { name: "Karim", role: "RISK_OPS", anyPassword: true },
  "sofia@bank-fintech.com": { name: "Sofia", role: "DEV", anyPassword: true },
  "yanis@bank-fintech.com": { name: "Yanis", role: "DEV", anyPassword: true },
  "mehdi@bank-fintech.com": { name: "Mehdi", role: "ADMIN", anyPassword: true },
  "analyst@sentinelrisk.ma": { name: "Analyst", role: "ANALYST", anyPassword: false },
  "riskops@sentinelrisk.ma": { name: "Risk Ops", role: "RISK_OPS", anyPassword: false },
  "dev@sentinelrisk.ma": { name: "Data Scientist", role: "DEV", anyPassword: false },
  "admin@sentinelrisk.ma": { name: "Admin", role: "ADMIN", anyPassword: false },
};

// État gardé en mémoire par le faux serveur
let reviewQueue: HumanReviewItemDto[] = MOCK_REVIEW_ITEMS.map((i) => structuredClone(i));
type FeedEntity = Record<string, unknown>;
let recentFeed: FeedEntity[] = [];

const auditId = () => "a-" + Math.floor(10000 + Math.random() * 89999);
const pick = <T,>(items: T[]): T => items[Math.floor(Math.random() * items.length)];

// Clients WebSocket connectés (pour diffuser QUEUE_UPDATED)
const clients = new Set<{ send: (data: string) => void }>();
const broadcast = (event: unknown) => clients.forEach((c) => c.send(JSON.stringify(event)));

/** Règle de décision du risk-service : incertain → revue ; p ≥ 0,90 → bloquée ; p ≤ 0,50 → approuvée ; sinon revue. */
function decide(probability: number, isUncertain: boolean): Decision {
  if (isUncertain) return "HUMAN_REVIEW";
  if (probability >= 0.9) return "BLOCKED";
  if (probability <= 0.5) return "APPROVED";
  return "HUMAN_REVIEW";
}

function randomEvent(): TxDecidedEvent {
  const r = Math.random();
  const decision: Decision = r < 0.8 ? "APPROVED" : r < 0.92 ? "BLOCKED" : "HUMAN_REVIEW";
  const probability = decision === "APPROVED" ? Math.random() * 0.05 : decision === "BLOCKED" ? 0.92 + Math.random() * 0.07 : 0.2 + Math.random() * 0.4;
  const uncertainty = decision === "HUMAN_REVIEW" ? 0.55 + Math.random() * 0.44 : Math.random() * 0.3;
  const amount = (20 + Math.random() * Math.random() * 3000).toFixed(2);
  return {
    type: "TX_DECIDED",
    tx_id: "TX-" + Math.random().toString(16).slice(2, 7).toUpperCase(),
    client_name: pick(["L. Benali", "S. Haddad", "M. Dupont", "A. Idrissi", "N. Rossi", "Y. Amrani"]),
    amount: `${amount} €`,
    channel: pick(["Card : FR", "Card : ES (new)", "SEPA : DE", "Wire : PL"]),
    decision,
    risk_score: Math.round(probability * 100),
    probability: Number(probability.toFixed(4)),
    uncertainty_score: Number(uncertainty.toFixed(3)),
    is_uncertain: decision === "HUMAN_REVIEW",
    conformal_interval: [],
    model_version: MODEL_VERSION,
    latency_ms: 25 + Math.floor(Math.random() * 40),
    audit_id: auditId(),
    timestamp: new Date().toISOString(),
  };
}

/** Une transaction décidée telle que la renvoie GET /api/v1/transactions (entité du service, en camelCase). */
function toEntity(e: TxDecidedEvent): FeedEntity {
  return {
    id: e.tx_id, accountId: "ACC-" + e.tx_id.slice(3), amount: Number.parseFloat(e.amount ?? "0"), currency: "EUR",
    channel: "card", merchantName: e.channel, status: "EVALUATED", decision: e.decision, riskScore: e.risk_score,
    probability: e.probability, uncertaintyScore: e.uncertainty_score, modelVersion: e.model_version,
    latencyMs: e.latency_ms, createdAt: e.timestamp,
  };
}

function addReviewItem(e: TxDecidedEvent) {
  reviewQueue = [
    {
      tx_id: e.tx_id,
      client: { id: "CUST-" + Math.floor(10000 + Math.random() * 89999), name: e.client_name ?? "—", account_age_days: 800, total_transactions: 90, fraud_history: 0 },
      transaction: { amount: Number.parseFloat(e.amount ?? "0"), currency: "EUR", channel: e.channel ?? "", merchant_category: "electronics_new", country: "ES", hour: new Date().getHours(), created_at: e.timestamp },
      model_evaluation: { decision: "HUMAN_REVIEW", predicted_class: "LEGITIME", probability: e.probability, uncertainty_score: e.uncertainty_score, conformal_interval: [], model_version: MODEL_VERSION },
      shap_factors: [],
      queue_sla_remaining_minutes: 15,
    },
    ...reviewQueue,
  ];
}

function kpis(): DashboardKpisDto {
  const jitter = (n: number, spread: number) => Math.round(n + (Math.random() - 0.5) * spread);
  return {
    transactions_24h: jitter(24891, 60),
    transactions_trend: "+4.2% vs hier",
    blocked_fraud: jitter(1284, 10),
    blocked_ratio: "0.65% du volume",
    human_review_queue: reviewQueue.length, // suit la vraie file de Human Review
    human_review_trend: "+41 en 1h",
    ml_latency_p95: jitter(42, 6),
    ml_latency_target: 50,
    pods_running: "12/12",
    hpa_status: "min 4 -> max 12 (actif)",
  };
}

// Règle simple pour un montant personnalisé (les 3 scénarios rejouent les vraies sorties du modèle mesurées par P2)
function simulate(p: SimulationPayload): SimulationResultDto {
  const demo = p.scenario !== "custom" ? DEMO_TRANSACTIONS[p.scenario] : undefined;
  let probability: number, uncertainty: number, isUncertain: boolean, interval: [number, number];
  if (demo) {
    ({ probability, uncertainty_score: uncertainty, is_uncertain: isUncertain, interval } = demo.expected);
  } else {
    probability = Math.min(0.99, 0.02 + p.amount / 20000);
    uncertainty = Number((1 - Math.abs(2 * probability - 1)).toFixed(3));
    isUncertain = uncertainty > 0.5;
    interval = [Math.max(0, probability - 0.2), Math.min(1, probability + 0.2)];
  }
  return {
    tx_id: "TX-" + Math.random().toString(16).slice(2, 7).toUpperCase(),
    status: decide(probability, isUncertain),
    probability: Number(probability.toFixed(6)),
    uncertainty_score: Number(uncertainty.toFixed(4)),
    is_uncertain: isUncertain,
    conformal_interval: interval,
    model_version: MODEL_VERSION,
    latency_ms: 30 + Math.floor(Math.random() * 40),
    audit_id: auditId(),
  };
}

// Simulation de panne pour les tests : ouvrir une page avec ?backend=down, ?backend=degraded ou ?backend=up.
// Le choix reste en mémoire jusqu'au rechargement de la page.
let backendMode: "up" | "down" | "degraded" = "up";
function currentMode() {
  const p = new URLSearchParams(window.location.search).get("backend");
  if (p === "up" || p === "down" || p === "degraded") backendMode = p;
  return backendMode;
}
const downResponse = () => HttpResponse.json({ message: "Service indisponible (simulé)" }, { status: 503 });

// Simulation d'un jeton expiré : ?auth=expire (le renouvellement réussit) ou ?auth=expire-all (il échoue).
// Une seule requête reçoit un 401, une fois par chargement de page.
let authTest: "expire" | "expire-all" | null = null;
let authTestSeen = false;
let authTestArmed = false;
function shouldExpireToken() {
  const p = new URLSearchParams(window.location.search).get("auth");
  if ((p === "expire" || p === "expire-all") && !authTestSeen) {
    authTestSeen = true;
    authTest = p;
    authTestArmed = true;
  }
  if (authTestArmed) {
    authTestArmed = false;
    return true;
  }
  return false;
}
// Vérifications communes aux routes protégées : panne simulée ou jeton expiré.
function guard() {
  if (currentMode() === "down") return downResponse();
  if (shouldExpireToken()) return HttpResponse.json({ message: "Jeton expiré" }, { status: 401 });
  return null;
}

function health(): SystemHealthDto {
  const degraded = currentMode() === "degraded";
  const jitter = (n: number, spread: number) => Math.round(n + (Math.random() - 0.5) * spread);
  const names = ["api-gateway", "api-gateway", "auth-service", "customer-service", "transaction-service", "transaction-service", "risk-service", "risk-service", "notification-service", "audit-service", "ml-service", "ml-service"];
  const pods = names.map((n, i) => ({
    name: `${n}-${(7 + i).toString(16)}d9f4c-${["4bk2p", "9xq7m", "2vn8t", "7hd3s", "5rj6w", "8cz1k"][i % 6]}`,
    ready: degraded && i === 10 ? "0/1 CrashLoopBackOff" : "1/1 Running",
    status: degraded && i === 10 ? "CrashLoopBackOff" : "Ready",
  }));
  return {
    api_gateway_rps: jitter(248, 30),
    p95_latency_ms: degraded ? jitter(420, 40) : jitter(118, 12),
    error_rate: degraded ? 0.032 : 0.003,
    replicas_active: degraded ? 11 : 12,
    ml_latency_ms: degraded ? jitter(410, 40) : jitter(38, 6),
    model_active_version: MODEL_VERSION,
    pods,
    hpa_events: [
      { event: "ScaleUp risk-service 4->6 replicas (CPU 78% > target 60%)", timestamp: "il y a 4 min" },
      { event: "ScaleDown ml-service 3->2 replicas (CPU 31% < target 60%)", timestamp: "il y a 18 min" },
    ],
  };
}

// Exports de P2 : le faux backend renvoie les fichiers copiés dans public/analytics/ (comme le ferait la Gateway)
const staticJson = async (file: string) => (await fetch(`${import.meta.env.BASE_URL}analytics/${file}`)).json();
const analyticsRoute = (path: string, file: string) =>
  http.get(`*/api/v1/analytics/${path}`, async () => {
    const blocked = guard();
    if (blocked) return blocked;
    return HttpResponse.json(await staticJson(file));
  });

// Faux WebSocket : une transaction décidée toutes les 3 secondes (événements du contrat websocket-events.json)
const liveFeed = ws.link("*/ws/tx");

export const handlers = [
  http.post("*/api/v1/auth/login", async ({ request }) => {
    const { email, password } = (await request.json()) as { email: string; password: string };
    await delay(400);
    const user = USERS[email?.toLowerCase()];
    if (!user || !password || (!user.anyPassword && password !== "sentinelrisk")) {
      return HttpResponse.json({ message: "Identifiants invalides" }, { status: 401 });
    }
    const body: LoginResponse = {
      token: "mock-access-" + Math.random().toString(36).slice(2),
      refresh_token: "mock-refresh-" + Math.random().toString(36).slice(2),
      role: user.role,
      name: user.name,
      email,
      organization: "Risk Operations",
      expires_in: 3600,
    };
    return HttpResponse.json(body);
  }),

  http.post("*/api/v1/auth/refresh", async ({ request }) => {
    const { refresh_token } = (await request.json()) as { refresh_token?: string };
    await delay(300);
    if (!refresh_token || authTest === "expire-all") {
      return HttpResponse.json({ error: "Invalid or expired refresh token" }, { status: 401 });
    }
    return HttpResponse.json({
      token: "mock-access-" + Math.random().toString(36).slice(2),
      refresh_token: "mock-refresh-" + Math.random().toString(36).slice(2),
      expires_in: 3600,
    });
  }),

  http.get("*/api/v1/system/health", async () => {
    await delay(300);
    const blocked = guard();
    if (blocked) return blocked;
    return HttpResponse.json(health());
  }),

  // Flux historique : entités du transaction-service (camelCase)
  http.get("*/api/v1/transactions", async ({ request }) => {
    const blocked = guard();
    if (blocked) return blocked;
    const limit = Number(new URL(request.url).searchParams.get("limit")) || 50;
    await delay(300);
    return HttpResponse.json(recentFeed.slice(0, limit));
  }),

  // File Human Review (contrat human-review-contract.json), triée par incertitude décroissante
  http.get("*/api/v1/transactions/human-review", async () => {
    await delay(300);
    const blocked = guard();
    if (blocked) return blocked;
    const sorted = [...reviewQueue].sort((a, b) => b.model_evaluation.uncertainty_score - a.model_evaluation.uncertainty_score);
    return HttpResponse.json(sorted);
  }),

  http.post("*/api/v1/transactions/simulate", async ({ request }) => {
    const p = (await request.json()) as SimulationPayload;
    await delay(500);
    // Astuce de test : un montant de 666 provoque une erreur serveur
    if (p.amount === 666) {
      return HttpResponse.json({ message: "Service ML indisponible (simulé)" }, { status: 503 });
    }
    if (!(p.amount > 0)) {
      return HttpResponse.json({ message: "Données de transaction invalides" }, { status: 422 });
    }
    return HttpResponse.json(simulate(p));
  }),

  http.post("*/api/v1/transactions/:id/review", async ({ params, request }) => {
    const { decision, comment } = (await request.json()) as { decision: string; comment?: string };
    await delay(400);
    // Astuce de test : un commentaire contenant #fail provoque une erreur serveur
    if (comment?.includes("#fail")) {
      return HttpResponse.json({ message: "Erreur serveur simulée" }, { status: 500 });
    }
    if (decision === "ESCALATED" && !comment?.trim()) {
      return HttpResponse.json({ message: "Un commentaire est obligatoire pour escalader." }, { status: 422 });
    }
    reviewQueue = reviewQueue.filter((t) => t.tx_id !== params.id);
    broadcast({ type: "QUEUE_UPDATED", pending: reviewQueue.length, delta: -1 });
    return HttpResponse.json({ status: "SUCCESS", tx_id: params.id, final_decision: decision, audit_id: auditId() });
  }),

  http.get("*/api/v1/analytics/umap", async ({ request }) => {
    const blocked = guard();
    if (blocked) return blocked;
    const q = new URL(request.url).searchParams;
    const method = q.get("method") ?? "umap";
    const dim = q.get("dimensions") ?? "2";
    if (!["umap", "tsne", "pca"].includes(method) || !["2", "3"].includes(dim)) {
      return HttpResponse.json({ error: "Paramètres invalides. method in [umap, tsne, pca], dimensions in [2, 3]." }, { status: 400 });
    }
    return HttpResponse.json(await staticJson(`projections/projection_${method}_${dim}d.json`));
  }),
  analyticsRoute("benchmark", "stat_validation.json"),
  analyticsRoute("shap-global", "shap_global.json"),
  analyticsRoute("uncertainty", "uncertainty.json"),

  http.get("*/api/v1/dashboard/kpis", async () => {
    await delay(350);
    const blocked = guard();
    if (blocked) return blocked;
    return HttpResponse.json(kpis());
  }),

  liveFeed.addEventListener("connection", ({ client }) => {
    clients.add(client);
    const timer = setInterval(() => {
      const event = randomEvent();
      recentFeed = [toEntity(event), ...recentFeed].slice(0, 50);
      client.send(JSON.stringify(event));
      if (event.decision === "HUMAN_REVIEW") {
        addReviewItem(event);
        client.send(JSON.stringify({ type: "QUEUE_UPDATED", pending: reviewQueue.length, delta: 1 }));
      }
    }, 3000);
    client.addEventListener("close", () => {
      clearInterval(timer);
      clients.delete(client);
    });
  }),
];
