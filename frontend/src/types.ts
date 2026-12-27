export type UserRole = "ANALYST" | "RISK_OPS" | "DEV" | "ADMIN";
export type Decision = "APPROVED" | "BLOCKED" | "HUMAN_REVIEW";
export interface User { name: string; email: string; role: UserRole; organization?: string }

export interface ClientInfo {
  id: string;
  name: string;
  accountAgeDays?: number;
  totalTransactions?: number;
  fraudHistory?: number;
}

/** Transaction telle qu'affichée par l'interface (construite à partir des réponses de l'API, voir api/adapters.ts). */
export interface Transaction {
  id: string; customer: string; amount: number; currency: string; channel: string;
  merchant: string; country: string; score: number; uncertainty: number;
  decision: Decision; modelVersion: string; createdAt: string; slaMinutes: number;
  shap: { feature: string; value: number }[];
  /** Intervalle de l'API (fréquence réelle de fraude parmi les transactions de score comparable). */
  interval?: [number, number];
  hour?: number;
  merchantCategory?: string;
  client?: ClientInfo;
}

export interface LoginResponse { token: string; refresh_token?: string; role: UserRole; name: string; email: string; organization?: string; expires_in?: number }

export type Scenario = "normal" | "fraud" | "uncertain" | "custom";
/** Corps de POST /api/v1/transactions/simulate (contrat OpenAPI v1.2). */
export interface SimulationPayload {
  scenario: Scenario;
  amount: number;
  currency: string;
  country: string;
  merchant_category: string;
  /** 29 variables numériques (V1..V28 + Amount) envoyées au modèle. */
  features?: Record<string, number>;
}
export interface SimulationResult {
  decision: Decision; probability: number; uncertainty_score: number;
  is_uncertain: boolean; interval?: [number, number]; model_version: string;
  tx_id?: string; audit_id?: string; latency_ms?: number;
}
export type ReviewAction = "APPROVE" | "REJECT" | "ESCALATE";
