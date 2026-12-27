import { describe, expect, it } from "vitest";
import { fromHumanReviewItem, fromSimulation, fromSystemHealth, fromTransactionEntity, fromTxDecided, parseAmount } from "../api/adapters";
import type { HumanReviewItemDto, SystemHealthDto } from "../api/contracts";

const reviewItem: HumanReviewItemDto = {
  tx_id: "TX-9F219",
  client: { id: "CUST-10428", name: "L. Benali", account_age_days: 2190, total_transactions: 214, fraud_history: 0 },
  transaction: { amount: 550, currency: "EUR", channel: "Card : ES (new)", merchant_category: "electronics_new", country: "ES", hour: 3 },
  model_evaluation: { decision: "HUMAN_REVIEW", predicted_class: "FRAUDE", probability: 0.52, uncertainty_score: 0.34, conformal_interval: [0.48, 0.56], model_version: "v4.2" },
  shap_factors: [
    { feature: "V14 = -0.3111", contribution: 0.31, type: "fraud_risk" },
    { feature: "V4 = -0.958", contribution: 1.5, type: "safe" },
  ],
  queue_sla_remaining_minutes: 4,
};

describe("contrat Human Review → interface", () => {
  it("convertit un élément de la file et donne un signe aux contributions SHAP selon leur type", () => {
    const tx = fromHumanReviewItem(reviewItem);
    expect(tx).toMatchObject({ id: "TX-9F219", customer: "L. Benali", amount: 550, currency: "EUR", score: 0.52, uncertainty: 0.34, slaMinutes: 4, modelVersion: "v4.2" });
    expect(tx.interval).toEqual([0.48, 0.56]);
    expect(tx.shap).toEqual([
      { feature: "V14 = -0.3111", value: 0.31 }, // vers la fraude : positif
      { feature: "V4 = -0.958", value: -1.5 }, // vers le légitime : négatif
    ]);
    expect(tx.client).toMatchObject({ accountAgeDays: 2190, totalTransactions: 214, fraudHistory: 0 });
  });

  it("n'affiche pas d'intervalle quand l'API n'en fournit pas", () => {
    const tx = fromHumanReviewItem({ ...reviewItem, model_evaluation: { ...reviewItem.model_evaluation, conformal_interval: [] } });
    expect(tx.interval).toBeUndefined();
  });
});

describe("événements WebSocket et flux historique", () => {
  it("lit un montant au format du contrat (« 550.00 € »)", () => {
    expect(parseAmount("550.00 €")).toEqual({ amount: 550, currency: "EUR" });
    expect(parseAmount("12,40 MAD")).toEqual({ amount: 12.4, currency: "MAD" });
    expect(parseAmount(undefined).amount).toBe(0);
  });

  it("convertit un événement TX_DECIDED en ligne du Live Feed", () => {
    const tx = fromTxDecided({ type: "TX_DECIDED", tx_id: "TX-1", client_name: "L. Benali", amount: "550.00 €", decision: "BLOCKED", risk_score: 97, probability: 0.97, uncertainty_score: 0.02 });
    expect(tx).toMatchObject({ id: "TX-1", customer: "L. Benali", amount: 550, currency: "EUR", decision: "BLOCKED", score: 0.97 });
  });

  it("accepte l'entité du service en camelCase comme le contrat en snake_case, et ignore les transactions pas encore décidées", () => {
    const camel = fromTransactionEntity({ id: "TX-2", accountId: "ACC-1", amount: 80, currency: "EUR", decision: "APPROVED", riskScore: 5, uncertaintyScore: 0.1, modelVersion: "v4.2", createdAt: "2026-12-22T10:00:00Z", merchantName: "ElectroShop" });
    expect(camel).toMatchObject({ id: "TX-2", customer: "ACC-1", score: 0.05, uncertainty: 0.1, modelVersion: "v4.2", merchant: "ElectroShop" });

    const snake = fromTransactionEntity({ id: "TX-3", amount: 80, decision: "HUMAN_REVIEW", probability: 0.5, uncertainty_score: 0.4, model_version: "v4.2", created_at: "2026-12-22T10:00:00Z" });
    expect(snake).toMatchObject({ score: 0.5, uncertainty: 0.4, modelVersion: "v4.2" });

    expect(fromTransactionEntity({ id: "TX-4", status: "PENDING" })).toBeNull();
  });
});

describe("simulateur", () => {
  it("renomme le champ status du contrat en decision", () => {
    const r = fromSimulation({ tx_id: "TX-5", status: "HUMAN_REVIEW", probability: 0.52, uncertainty_score: 0.34, is_uncertain: true, conformal_interval: [0.48, 0.56], model_version: "v4.2" });
    expect(r).toMatchObject({ decision: "HUMAN_REVIEW", is_uncertain: true, interval: [0.48, 0.56] });
  });
});

describe("santé du système (statut déduit des pods)", () => {
  const base: SystemHealthDto = {
    api_gateway_rps: 1842, p95_latency_ms: 118, error_rate: 0.003, replicas_active: 6, ml_latency_ms: 38, model_active_version: "v4.2",
    pods: [{ name: "risk-service-1", ready: "1/1 Running", status: "Ready" }, { name: "ml-service-1", ready: "1/1 Running", status: "Ready" }],
    hpa_events: [],
  };

  it("UP quand tous les pods sont prêts, avec le taux d'erreur converti en pourcentage", () => {
    const h = fromSystemHealth(base);
    expect(h.status).toBe("UP");
    expect(h.error_rate_pct).toBe(0.3);
    expect(h.degraded_reason).toBeUndefined();
  });

  it("DEGRADED avec la liste des pods en cause quand l'un d'eux n'est pas prêt", () => {
    const h = fromSystemHealth({ ...base, pods: [base.pods[0], { name: "ml-service-1", ready: "0/1", status: "CrashLoopBackOff" }] });
    expect(h.status).toBe("DEGRADED");
    expect(h.degraded_reason).toContain("ml-service-1");
  });

  it("DOWN quand aucun pod n'est prêt", () => {
    const h = fromSystemHealth({ ...base, pods: base.pods.map((p) => ({ ...p, status: "Pending" })) });
    expect(h.status).toBe("DOWN");
  });
});
