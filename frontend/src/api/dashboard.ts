import { api } from "./client";
import { fromTransactionEntity } from "./adapters";
import type { DashboardKpisDto } from "./contracts";
import type { Transaction } from "../types";

export type DashboardKpis = DashboardKpisDto;

/** GET /api/v1/dashboard/kpis : les 5 indicateurs du haut du Dashboard. */
export async function fetchKpis(): Promise<DashboardKpis> {
  const { data } = await api.get<DashboardKpis>("/api/v1/dashboard/kpis");
  return data;
}

/** GET /api/v1/transactions?limit=N : liste initiale et polling de secours du Live Feed. */
export async function fetchRecentTransactions(limit: number): Promise<Transaction[]> {
  const { data } = await api.get<unknown>("/api/v1/transactions", { params: { limit } });
  const list = Array.isArray(data) ? data : (data as { items?: unknown[] } | null)?.items ?? [];
  return list
    .map((r) => fromTransactionEntity(r as Record<string, unknown>))
    .filter((t): t is Transaction => t !== null);
}
