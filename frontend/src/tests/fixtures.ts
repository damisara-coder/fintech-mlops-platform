import type { Transaction } from "../types";

/** Fabrique une transaction de test complète (seuls les champs utiles changent d'un test à l'autre). */
export function makeTx(id: string, overrides: Partial<Transaction> = {}): Transaction {
  return {
    id,
    customer: "Amine B.",
    amount: 1200,
    currency: "MAD",
    channel: "Mobile",
    merchant: "TechZone",
    country: "MA",
    score: 0.5,
    uncertainty: 0.3,
    decision: "HUMAN_REVIEW",
    modelVersion: "fraud-xgb-test",
    createdAt: "2026-01-01T10:00:00.000Z",
    slaMinutes: 15,
    shap: [],
    ...overrides,
  };
}
