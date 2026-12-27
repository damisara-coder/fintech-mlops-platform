import type { ClientInfo, Decision, SimulationResult, Transaction } from "../types";
import type { HumanReviewItemDto, SimulationResultDto, SystemHealthDto, TxDecidedEvent } from "./contracts";
import type { SystemHealth } from "./health";

const DECISIONS: Decision[] = ["APPROVED", "BLOCKED", "HUMAN_REVIEW"];
const isDecision = (v: unknown): v is Decision => typeof v === "string" && (DECISIONS as string[]).includes(v);
const asInterval = (v: unknown): [number, number] | undefined =>
  Array.isArray(v) && v.length === 2 && v.every((n) => typeof n === "number") ? [v[0], v[1]] : undefined;

/** Le contrat donne une contribution positive et un « type » : on en déduit le sens (vers la fraude ou vers le légitime). */
export function signedContribution(contribution: number, type: string): number {
  if (type === "safe") return -Math.abs(contribution);
  if (type === "fraud_risk") return Math.abs(contribution);
  return contribution;
}

/** Élément de la file Human Review (GET /api/v1/transactions/human-review) → Transaction d'interface. */
export function fromHumanReviewItem(i: HumanReviewItemDto): Transaction {
  const t = i.transaction;
  const m = i.model_evaluation;
  const client: ClientInfo = {
    id: i.client.id,
    name: i.client.name,
    accountAgeDays: i.client.account_age_days,
    totalTransactions: i.client.total_transactions,
    fraudHistory: i.client.fraud_history,
  };
  return {
    id: i.tx_id,
    customer: i.client.name,
    amount: t.amount,
    currency: t.currency,
    channel: t.channel,
    merchant: t.merchant_category,
    country: t.country,
    score: m.probability,
    uncertainty: m.uncertainty_score,
    decision: m.decision,
    modelVersion: m.model_version,
    createdAt: t.created_at ?? "",
    slaMinutes: i.queue_sla_remaining_minutes ?? 0,
    shap: (i.shap_factors ?? []).map((s) => ({ feature: s.feature, value: signedContribution(s.contribution, s.type) })),
    interval: asInterval(m.conformal_interval),
    hour: t.hour,
    merchantCategory: t.merchant_category,
    client,
  };
}

/** « 550.00 € » → { amount: 550, currency: "EUR" } */
export function parseAmount(raw: string | number | undefined): { amount: number; currency: string } {
  if (typeof raw === "number") return { amount: raw, currency: "EUR" };
  const text = String(raw ?? "");
  const amount = Number.parseFloat(text.replace(/[^0-9.,-]/g, "").replace(",", "."));
  const currency = text.includes("€") ? "EUR" : text.includes("$") ? "USD" : /MAD|DH/i.test(text) ? "MAD" : "EUR";
  return { amount: Number.isFinite(amount) ? amount : 0, currency };
}

/** Événement WebSocket TX_DECIDED → ligne du Live Feed. */
export function fromTxDecided(e: TxDecidedEvent): Transaction {
  const { amount, currency } = parseAmount(e.amount);
  return {
    id: e.tx_id,
    customer: e.client_name ?? "—",
    amount,
    currency,
    channel: e.channel ?? "",
    merchant: "",
    country: "",
    score: e.probability,
    uncertainty: e.uncertainty_score,
    decision: e.decision,
    modelVersion: e.model_version ?? "—",
    createdAt: e.timestamp ?? new Date().toISOString(),
    slaMinutes: 0,
    shap: [],
    interval: asInterval(e.conformal_interval),
  };
}

const pick = (o: Record<string, unknown>, ...keys: string[]): unknown => {
  for (const k of keys) if (o[k] !== undefined && o[k] !== null) return o[k];
  return undefined;
};

/**
 * Élément de GET /api/v1/transactions. Le contrat (TransactionItem) est en snake_case mais le service renvoie
 * l'entité JPA en camelCase : on accepte les deux. Une transaction sans décision (encore PENDING) renvoie null.
 */
export function fromTransactionEntity(raw: Record<string, unknown>): Transaction | null {
  const decision = pick(raw, "decision");
  if (!isDecision(decision)) return null;
  const probability = pick(raw, "probability");
  const riskScore = pick(raw, "risk_score", "riskScore");
  const score = typeof probability === "number" ? probability : typeof riskScore === "number" ? riskScore / 100 : 0;
  const amount = pick(raw, "amount");
  return {
    id: String(pick(raw, "id", "tx_id", "txId") ?? ""),
    customer: String(pick(raw, "account_id", "accountId") ?? "—"),
    amount: typeof amount === "number" ? amount : Number(amount) || 0,
    currency: String(pick(raw, "currency") ?? "EUR"),
    channel: String(pick(raw, "channel") ?? ""),
    merchant: String(pick(raw, "merchant_name", "merchantName") ?? ""),
    country: String(pick(raw, "ip_country", "ipCountry") ?? ""),
    score,
    uncertainty: Number(pick(raw, "uncertainty_score", "uncertaintyScore") ?? 0),
    decision,
    modelVersion: String(pick(raw, "model_version", "modelVersion") ?? "—"),
    createdAt: String(pick(raw, "created_at", "createdAt") ?? ""),
    slaMinutes: 0,
    shap: [],
  };
}

export function fromSimulation(d: SimulationResultDto): SimulationResult {
  return {
    decision: d.status,
    probability: d.probability,
    uncertainty_score: d.uncertainty_score,
    is_uncertain: d.is_uncertain,
    interval: asInterval(d.conformal_interval),
    model_version: d.model_version,
    tx_id: d.tx_id,
    audit_id: d.audit_id,
    latency_ms: d.latency_ms,
  };
}

/**
 * Santé du système. Le contrat ne fournit pas de statut global : on le déduit des pods.
 * Tous Ready → UP ; au moins un pod pas prêt → DEGRADED ; aucun pod prêt → DOWN.
 */
export function fromSystemHealth(d: SystemHealthDto): SystemHealth {
  const pods = d.pods ?? [];
  const notReady = pods.filter((p) => !["ready", "running"].includes(p.status.toLowerCase()));
  let status: SystemHealth["status"] = "UP";
  if (pods.length > 0 && notReady.length === pods.length) status = "DOWN";
  else if (notReady.length > 0) status = "DEGRADED";
  return {
    status,
    degraded_reason: notReady.length ? `Pods non prêts : ${notReady.map((p) => p.name).join(", ")}.` : undefined,
    model_version: d.model_active_version,
    gateway_rps: d.api_gateway_rps,
    p95_latency_ms: d.p95_latency_ms,
    ml_latency_ms: d.ml_latency_ms,
    error_rate_pct: Number((d.error_rate * 100).toFixed(2)),
    replicas_active: d.replicas_active,
    pods,
    hpa_events: d.hpa_events ?? [],
  };
}
