import { useState, type ChangeEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, Check, Gauge, Play, ShieldAlert, Sparkles } from "lucide-react";
import { PageTitle } from "../components/ui";
import { isMockMode } from "../api/client";
import { runSimulation } from "../api/simulate";
import { DEMO_TRANSACTIONS, type DemoScenario } from "../data/demoTransactions";
import type { SimulationPayload, SimulationResult } from "../types";

interface FormState {
  amount: string;
  currency: string;
  country: string;
  merchant_category: string;
}

// Champs métier cohérents avec chaque scénario (mêmes valeurs par défaut que le backend, ADR-003).
const SCENARIOS: Record<DemoScenario, { title: string; desc: string; values: FormState }> = {
  normal: {
    title: "Normal",
    desc: "Low-risk transaction",
    values: { amount: String(DEMO_TRANSACTIONS.normal.features.Amount), currency: "EUR", country: "FR", merchant_category: "bakery_groceries" },
  },
  fraud: {
    title: "Fraud",
    desc: "High-risk transaction",
    values: { amount: String(DEMO_TRANSACTIONS.fraud.features.Amount), currency: "EUR", country: "PL", merchant_category: "wire_transfer_foreign" },
  },
  uncertain: {
    title: "Uncertain",
    desc: "Requires human review",
    values: { amount: String(DEMO_TRANSACTIONS.uncertain.features.Amount), currency: "EUR", country: "ES", merchant_category: "electronics_new" },
  },
};

const DECISION_TITLE = { APPROVED: "Approved", BLOCKED: "Blocked", HUMAN_REVIEW: "Human review required" } as const;

type Errors = Partial<Record<keyof FormState, string>>;

function validate(f: FormState): Errors {
  const e: Errors = {};
  const amount = Number(f.amount);
  if (f.amount === "" || !Number.isFinite(amount) || amount <= 0) e.amount = "Enter an amount greater than 0.";
  else if (amount > 10_000_000) e.amount = "Amount is too large (max 10,000,000).";
  return e;
}

export default function Simulator() {
  const [base, setBase] = useState<DemoScenario>("normal"); // transaction réelle de P2 qui fournit les 29 features
  const [edited, setEdited] = useState(false); // vrai dès que l'utilisateur modifie un champ
  const [form, setForm] = useState<FormState>(SCENARIOS.normal.values);
  const [errors, setErrors] = useState<Errors>({});

  const mutation = useMutation<SimulationResult, Error, SimulationPayload>({
    mutationFn: runSimulation,
    onSuccess: () => toast.success("Simulation terminée."),
    onError: (err) => toast.error(`Simulation impossible : ${err.message}`),
  });
  const result = mutation.data;

  const pick = (id: DemoScenario) => {
    setBase(id);
    setEdited(false);
    setForm(SCENARIOS[id].values);
    setErrors({});
    mutation.reset();
  };

  const field = (name: keyof FormState) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setForm((f) => ({ ...f, [name]: e.target.value }));
    setErrors((er) => ({ ...er, [name]: undefined }));
    setEdited(true); // saisie personnalisée
  };

  const run = () => {
    const found = validate(form);
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    mutation.mutate({
      scenario: edited ? "custom" : base,
      amount: Number(form.amount),
      currency: form.currency,
      country: form.country,
      merchant_category: form.merchant_category,
      features: DEMO_TRANSACTIONS[base].features,
    });
  };

  return (
    <>
      <PageTitle eyebrow="RISK ENGINE / PLAYGROUND" title="Payment simulator" desc="Test model outcomes with real test transactions or a custom amount." />
      <div className="demo-banner">
        <Sparkles size={16} />
        <span>
          <b>Simulation mode</b> —{" "}
          {isMockMode()
            ? "Requests go to the mock API (MSW). The three scenarios replay the real model outputs measured by P2; custom amounts use a simple rule."
            : "Requests traverse the real risk chain (risk-service → ML serving)."}
        </span>
      </div>

      <div className="sim-grid">
        <section className="panel sim-form">
          <div className="panel-head">
            <div><h3>Transaction input</h3><p>Choose a scenario to prefill the form, or edit the fields</p></div>
          </div>

          <div className="scenario-grid">
            {(Object.keys(SCENARIOS) as DemoScenario[]).map((id) => (
              <button key={id} type="button" className={`scenario-card ${!edited && base === id ? "chosen" : ""}`} onClick={() => pick(id)}>
                <span className={`scenario-icon ${id}`}>
                  {id === "normal" ? <Check size={17} /> : id === "fraud" ? <ShieldAlert size={17} /> : <AlertTriangle size={17} />}
                </span>
                <b>{SCENARIOS[id].title}</b>
                <small>{SCENARIOS[id].desc}</small>
              </button>
            ))}
          </div>

          <div className="form-grid">
            <label>Amount
              <input type="number" min="0" step="0.01" value={form.amount} onChange={field("amount")} />
              {errors.amount ? <small className="form-error">{errors.amount}</small> : <small className="helper">The only field that changes the model prediction.</small>}
            </label>
            <label>Currency
              <select value={form.currency} onChange={field("currency")}>
                <option>EUR</option><option>MAD</option><option>USD</option>
              </select>
            </label>
            <label>Country
              <select value={form.country} onChange={field("country")}>
                <option value="FR">France (FR)</option><option value="ES">Spain (ES)</option><option value="PL">Poland (PL)</option>
                <option value="MA">Morocco (MA)</option><option value="DE">Germany (DE)</option><option value="NG">Nigeria (NG)</option>
              </select>
            </label>
            <label>Merchant category
              <select value={form.merchant_category} onChange={field("merchant_category")}>
                <option value="bakery_groceries">bakery_groceries</option>
                <option value="electronics_new">electronics_new</option>
                <option value="wire_transfer_foreign">wire_transfer_foreign</option>
                <option value="travel">travel</option>
                <option value="digital_services">digital_services</option>
              </select>
            </label>
          </div>
          <p className="interval-note">
            Le modèle reçoit les 29 variables (V1..V28 + Amount) de la transaction de test « {SCENARIOS[base].title} ». Pays, devise et catégorie sont des champs métier : stockés et affichés, mais non envoyés au modèle (ADR-003).
          </p>

          <button className="btn primary full" onClick={run} disabled={mutation.isPending}>
            {mutation.isPending ? "Running…" : <><Play size={15} fill="currentColor" /> Run prediction</>}
          </button>
        </section>

        <section className="panel result-panel">
          <div className="panel-head">
            <div><h3>Prediction result</h3><p>Model response and decision trace</p></div>
            <span className="live-label"><i /> {mutation.isPending ? "RUNNING" : "READY"}</span>
          </div>

          {result ? (
            <div className="result-content">
              <div className={`result-symbol ${result.decision.toLowerCase()}`}>
                {result.decision === "APPROVED" ? <Check size={28} /> : result.decision === "BLOCKED" ? <ShieldAlert size={28} /> : <AlertTriangle size={28} />}
              </div>
              <div className="eyebrow">MODEL DECISION</div>
              <h2>{DECISION_TITLE[result.decision]}</h2>
              <p className="result-desc">
                {result.is_uncertain ? "The model is uncertain: this transaction is sent to a human reviewer." : "The prediction was returned with high confidence."}
              </p>
              <div className="result-stats">
                <div><small>Probability</small><b>{(result.probability * 100).toFixed(2)}%</b></div>
                <div><small>Uncertainty</small><b>{(result.uncertainty_score * 100).toFixed(1)}%</b></div>
                <div><small>Latency</small><b>{result.latency_ms ?? "—"} ms</b></div>
              </div>
              {result.interval && (
                <p className="interval-note">
                  Interval {result.interval[0].toFixed(3)} – {result.interval[1].toFixed(3)} : fréquence réelle de fraude parmi les transactions de score comparable, pas un intervalle de confiance sur le score.
                </p>
              )}
              <div className="result-meta">
                <span>Model version</span><b>{result.model_version}</b>
                <span>Transaction</span><b className="mono">{result.tx_id ?? "—"}</b>
                <span>Audit ID</span><b className="mono">{result.audit_id ?? "—"}</b>
              </div>
              <button className="btn secondary full" onClick={() => mutation.reset()}>Reset simulation</button>
            </div>
          ) : (
            <div className="empty-state result-empty">
              <div className="empty-illustration"><Gauge size={30} /></div>
              <b>{mutation.isPending ? "Running prediction…" : "Ready to simulate"}</b>
              <span>Select a scenario and run a prediction to see the model response here.</span>
            </div>
          )}
        </section>
      </div>
    </>
  );
}
