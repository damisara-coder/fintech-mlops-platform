import { api } from "./client";
import { fromSystemHealth } from "./adapters";
import type { SystemHealthDto } from "./contracts";

export type ServiceStatus = "UP" | "DEGRADED" | "DOWN";

export interface PodStatus { name: string; ready: string; status: string }
export interface HpaEvent { event: string; timestamp: string }

/**
 * Santé du système telle qu'utilisée par l'interface (GET /api/v1/system/health, voir adapters.fromSystemHealth).
 * Les champs optionnels absents sont affichés « — » : on n'invente jamais de métrique.
 */
export interface SystemHealth {
  status: ServiceStatus;
  degraded_reason?: string;
  model_version?: string;
  gateway_rps?: number;
  p95_latency_ms?: number;
  ml_latency_ms?: number;
  error_rate_pct?: number;
  replicas_active?: number;
  pods: PodStatus[];
  hpa_events: HpaEvent[];
}

export async function fetchHealth(): Promise<SystemHealth> {
  const { data } = await api.get<SystemHealthDto>("/api/v1/system/health");
  return fromSystemHealth(data);
}
