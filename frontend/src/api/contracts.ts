/**
 * Formes brutes des réponses de l'API, telles que définies dans docs/contracts/ (openapi-spec.yaml v1.2.0,
 * human-review-contract.json, websocket-events.json). Les écrans n'utilisent pas ces types directement :
 * api/adapters.ts les convertit en types d'interface (types.ts).
 */
import type { Decision } from "../types";

export interface HumanReviewItemDto {
  tx_id: string;
  client: { id: string; name: string; account_age_days?: number; total_transactions?: number; fraud_history?: number; confidence_score?: number };
  transaction: {
    amount: number; currency: string; channel: string; merchant_category: string; country: string; hour: number;
    is_recurring_merchant?: boolean; three_d_secure_passed?: boolean; created_at?: string;
  };
  model_evaluation: {
    decision: Decision; predicted_class: string; probability: number; uncertainty_score: number;
    conformal_interval: number[]; model_version: string;
  };
  shap_factors: { feature: string; contribution: number; type: "fraud_risk" | "safe" | "neutral" }[];
  queue_sla_remaining_minutes?: number;
}

export interface SimulationResultDto {
  tx_id: string; status: Decision; probability: number; uncertainty_score: number; is_uncertain: boolean;
  conformal_interval?: number[]; model_version: string; latency_ms?: number; audit_id?: string;
}

export interface ReviewResponseDto { status: string; tx_id: string; final_decision: string; audit_id: string }

export interface DashboardKpisDto {
  transactions_24h: number; transactions_trend: string;
  blocked_fraud: number; blocked_ratio: string;
  human_review_queue: number; human_review_trend: string;
  ml_latency_p95: number; ml_latency_target: number;
  pods_running: string; hpa_status: string;
}

export interface SystemHealthDto {
  api_gateway_rps: number; p95_latency_ms: number; error_rate: number; replicas_active: number;
  ml_latency_ms: number; model_active_version: string;
  pods: { name: string; ready: string; status: string }[];
  hpa_events: { event: string; timestamp: string }[];
}

/** Événements WebSocket (canal /ws/tx). */
export interface TxDecidedEvent {
  type: "TX_DECIDED"; tx_id: string; client_name?: string; amount?: string; channel?: string;
  decision: Decision; risk_score: number; probability: number; uncertainty_score: number;
  is_uncertain?: boolean; conformal_interval?: number[]; model_version?: string; latency_ms?: number;
  audit_id?: string; timestamp?: string;
}
export interface QueueUpdatedEvent { type: "QUEUE_UPDATED"; pending: number; delta?: number }
export interface PodEvent { type: "POD_EVENT"; pod: string; state: string; timestamp?: string }
export type WsEvent = TxDecidedEvent | QueueUpdatedEvent | PodEvent;
