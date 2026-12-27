import { api } from "./client";
import { fromSimulation } from "./adapters";
import type { SimulationResultDto } from "./contracts";
import type { SimulationPayload, SimulationResult } from "../types";

/** POST /api/v1/transactions/simulate (synchrone, traverse toute la chaîne risk → ML). */
export async function runSimulation(payload: SimulationPayload): Promise<SimulationResult> {
  const { data } = await api.post<SimulationResultDto>("/api/v1/transactions/simulate", payload);
  return fromSimulation(data);
}
