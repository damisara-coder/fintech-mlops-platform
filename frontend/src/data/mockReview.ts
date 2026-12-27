import type { HumanReviewItemDto } from "../api/contracts";

/**
 * Données de démonstration de la file Human Review.
 * Les probabilités, scores d'incertitude et contributions SHAP viennent de transactions RÉELLES du lot de test de P2
 * (ml-research/artifacts/explainability/review_explanations.json). Clients, montants et champs métier sont fictifs
 * (ADR-003 : champs métier affichés, non envoyés au modèle).
 */
export const MOCK_REVIEW_ITEMS: HumanReviewItemDto[] = [
  {
    tx_id: "TX-148340",
    client: { id: "CUST-10428", name: "L. Benali", account_age_days: 2190, total_transactions: 214, fraud_history: 0 },
    transaction: { amount: 550.0, currency: "EUR", channel: "Card : ES (new)", merchant_category: "electronics_new", country: "ES", hour: 3, created_at: "2026-12-22T01:12:44Z" },
    model_evaluation: { decision: "HUMAN_REVIEW", predicted_class: "LEGITIME", probability: 0.228346, uncertainty_score: 0.997, conformal_interval: [], model_version: "fraud-xgboost-1.0.0" },
    shap_factors: [{"feature": "V14 = -6.440", "contribution": 3.95, "type": "fraud_risk"}, {"feature": "V4 = 4.810", "contribution": 1.595, "type": "fraud_risk"}, {"feature": "V7 = 1.347", "contribution": -1.405, "type": "safe"}, {"feature": "V10 = -2.193", "contribution": 0.79, "type": "fraud_risk"}, {"feature": "V12 = -4.280", "contribution": 0.564, "type": "fraud_risk"}, {"feature": "V8 = -0.567", "contribution": 0.533, "type": "fraud_risk"}, {"feature": "V28 = 0.101", "contribution": 0.371, "type": "fraud_risk"}],
    queue_sla_remaining_minutes: 4,
  },
  {
    tx_id: "TX-004886",
    client: { id: "CUST-20817", name: "S. Haddad", account_age_days: 640, total_transactions: 58, fraud_history: 0 },
    transaction: { amount: 129.9, currency: "EUR", channel: "Card : FR", merchant_category: "travel", country: "FR", hour: 14, created_at: "2026-12-22T02:12:44Z" },
    model_evaluation: { decision: "HUMAN_REVIEW", predicted_class: "LEGITIME", probability: 0.209177, uncertainty_score: 0.985, conformal_interval: [], model_version: "fraud-xgboost-1.0.0" },
    shap_factors: [{"feature": "V4 = 2.330", "contribution": 1.643, "type": "fraud_risk"}, {"feature": "V12 = -6.560", "contribution": 1.5, "type": "fraud_risk"}, {"feature": "V17 = -4.782", "contribution": 0.738, "type": "fraud_risk"}, {"feature": "V14 = -1.470", "contribution": 0.699, "type": "fraud_risk"}, {"feature": "V8 = -0.399", "contribution": 0.347, "type": "fraud_risk"}, {"feature": "V6 = -0.076", "contribution": -0.304, "type": "safe"}, {"feature": "Amount = 239.93", "contribution": 0.28, "type": "fraud_risk"}],
    queue_sla_remaining_minutes: 11,
  },
  {
    tx_id: "TX-010578",
    client: { id: "CUST-31552", name: "M. Dupont", account_age_days: 3120, total_transactions: 402, fraud_history: 0 },
    transaction: { amount: 2400.0, currency: "EUR", channel: "SEPA : DE", merchant_category: "digital_services", country: "DE", hour: 22, created_at: "2026-12-22T03:12:44Z" },
    model_evaluation: { decision: "HUMAN_REVIEW", predicted_class: "LEGITIME", probability: 0.256965, uncertainty_score: 0.972, conformal_interval: [], model_version: "fraud-xgboost-1.0.0" },
    shap_factors: [{"feature": "V14 = -13.624", "contribution": 5.88, "type": "fraud_risk"}, {"feature": "V7 = -7.713", "contribution": 1.745, "type": "fraud_risk"}, {"feature": "V8 = 2.244", "contribution": -1.234, "type": "safe"}, {"feature": "V28 = 0.813", "contribution": -1.105, "type": "safe"}, {"feature": "Amount = 89.99", "contribution": -0.694, "type": "safe"}, {"feature": "V4 = 5.694", "contribution": 0.514, "type": "fraud_risk"}, {"feature": "V12 = -15.118", "contribution": 0.476, "type": "fraud_risk"}],
    queue_sla_remaining_minutes: 7,
  },
  {
    tx_id: "TX-093461",
    client: { id: "CUST-44019", name: "A. Idrissi", account_age_days: 95, total_transactions: 12, fraud_history: 0 },
    transaction: { amount: 8000.0, currency: "EUR", channel: "Wire : PL", merchant_category: "wire_transfer_foreign", country: "PL", hour: 9, created_at: "2026-12-22T04:12:44Z" },
    model_evaluation: { decision: "HUMAN_REVIEW", predicted_class: "LEGITIME", probability: 0.185219, uncertainty_score: 0.961, conformal_interval: [], model_version: "fraud-xgboost-1.0.0" },
    shap_factors: [{"feature": "V4 = 2.743", "contribution": 1.772, "type": "fraud_risk"}, {"feature": "V14 = -1.880", "contribution": 1.192, "type": "fraud_risk"}, {"feature": "V1 = 1.080", "contribution": 0.458, "type": "fraud_risk"}, {"feature": "V28 = 0.063", "contribution": 0.443, "type": "fraud_risk"}, {"feature": "V11 = 2.140", "contribution": 0.348, "type": "fraud_risk"}, {"feature": "V10 = -0.194", "contribution": -0.282, "type": "safe"}, {"feature": "V2 = 0.963", "contribution": 0.195, "type": "fraud_risk"}],
    queue_sla_remaining_minutes: 19,
  },
  {
    tx_id: "TX-034096",
    client: { id: "CUST-50733", name: "N. Rossi", account_age_days: 1480, total_transactions: 167, fraud_history: 1 },
    transaction: { amount: 36.5, currency: "EUR", channel: "Card : MA", merchant_category: "bakery_groceries", country: "MA", hour: 17, created_at: "2026-12-22T05:12:44Z" },
    model_evaluation: { decision: "HUMAN_REVIEW", predicted_class: "LEGITIME", probability: 0.276588, uncertainty_score: 0.956, conformal_interval: [], model_version: "fraud-xgboost-1.0.0" },
    shap_factors: [{"feature": "V19 = 1.191", "contribution": 1.321, "type": "fraud_risk"}, {"feature": "V14 = -0.917", "contribution": 0.769, "type": "fraud_risk"}, {"feature": "V16 = 1.582", "contribution": 0.656, "type": "fraud_risk"}, {"feature": "V4 = -0.567", "contribution": -0.438, "type": "safe"}, {"feature": "V6 = -0.358", "contribution": 0.368, "type": "fraud_risk"}, {"feature": "V28 = 0.036", "contribution": 0.331, "type": "fraud_risk"}, {"feature": "V1 = 1.190", "contribution": 0.329, "type": "fraud_risk"}],
    queue_sla_remaining_minutes: 25,
  },
  {
    tx_id: "TX-172172",
    client: { id: "CUST-61290", name: "Y. Amrani", account_age_days: 420, total_transactions: 39, fraud_history: 0 },
    transaction: { amount: 780.0, currency: "EUR", channel: "Card : ES (new)", merchant_category: "electronics_new", country: "ES", hour: 1, created_at: "2026-12-22T06:12:44Z" },
    model_evaluation: { decision: "HUMAN_REVIEW", predicted_class: "LEGITIME", probability: 0.17047, uncertainty_score: 0.945, conformal_interval: [], model_version: "fraud-xgboost-1.0.0" },
    shap_factors: [{"feature": "V14 = -6.754", "contribution": 4.072, "type": "fraud_risk"}, {"feature": "V7 = 1.980", "contribution": -1.444, "type": "safe"}, {"feature": "V4 = 3.580", "contribution": 1.35, "type": "fraud_risk"}, {"feature": "V10 = -2.277", "contribution": 0.965, "type": "fraud_risk"}, {"feature": "V12 = -3.013", "contribution": 0.566, "type": "fraud_risk"}, {"feature": "V13 = -3.135", "contribution": 0.531, "type": "fraud_risk"}, {"feature": "V28 = 0.301", "contribution": -0.372, "type": "safe"}],
    queue_sla_remaining_minutes: 13,
  },
];
