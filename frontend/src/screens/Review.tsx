import { useCallback, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, ArrowUpRight, Check, CircleDot, Clock3, Filter, ShieldAlert, ShieldCheck } from "lucide-react";
import { PageTitle, Status } from "../components/ui";
import { money } from "../utils/format";
import { isMockMode } from "../api/client";
import { fetchReviewQueue, submitReview } from "../api/review";
import type { ReviewAction, Transaction } from "../types";

const KEY = ["review-queue"];
const LABEL: Record<ReviewAction, string> = { APPROVE: "Approved", REJECT: "Rejected", ESCALATE: "Escalated" };

interface Vars { id: string; action: ReviewAction; comment: string }

export default function Review() {
  const qc = useQueryClient();
  const { data, isLoading, isError, refetch } = useQuery({ queryKey: KEY, queryFn: fetchReviewQueue });
  const [selected, setSelected] = useState("");
  const [comment, setComment] = useState("");

  const sorted = useMemo(() => [...(data ?? [])].sort((a, b) => b.uncertainty - a.uncertainty), [data]);
  const tx = sorted.find((t) => t.id === selected) ?? sorted[0];
  const maxShap = Math.max(0.0001, ...(tx?.shap ?? []).map((s) => Math.abs(s.value)));

  const mutation = useMutation<{ audit_id: string }, Error, Vars, { previous?: Transaction[] }>({
    mutationFn: (v) => submitReview(v.id, v.action, v.comment),
    // 1) retrait immédiat de la ligne, avant même la réponse du serveur
    onMutate: async (v) => {
      await qc.cancelQueries({ queryKey: KEY });
      const previous = qc.getQueryData<Transaction[]>(KEY);
      qc.setQueryData<Transaction[]>(KEY, (old) => (old ?? []).filter((t) => t.id !== v.id));
      return { previous };
    },
    // 2) retour en arrière si le serveur répond une erreur
    onError: (err, v, ctx) => {
      if (ctx?.previous) qc.setQueryData(KEY, ctx.previous);
      setSelected(v.id);
      setComment(v.comment);
      toast.error(`Échec : ${err.message}. La transaction est remise dans la file.`);
    },
    onSuccess: (res, v) => toast.success(`${LABEL[v.action]} — audit ${res.audit_id}`),
    onSettled: () => qc.invalidateQueries({ queryKey: KEY }),
  });
  const { mutate } = mutation;

  const decide = useCallback(
    (action: ReviewAction) => {
      if (!tx) return;
      if (action === "ESCALATE" && !comment.trim()) {
        toast.error("Un commentaire est obligatoire pour escalader.");
        document.getElementById("review-note")?.focus();
        return;
      }
      mutate({ id: tx.id, action, comment });
      setComment("");
      setSelected("");
    },
    [tx, comment, mutate]
  );

  // Raccourcis clavier : A = approve, R = reject, E = escalate
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) || e.ctrlKey || e.metaKey || e.altKey) return;
      const k = e.key.toLowerCase();
      if (k === "a") decide("APPROVE");
      else if (k === "r") decide("REJECT");
      else if (k === "e") decide("ESCALATE");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [decide]);

  return (
    <>
      <PageTitle eyebrow="OPERATIONS / HUMAN OVERSIGHT" title="Human review queue" desc="Review uncertain predictions and record a human decision." />
      <div className="demo-banner">
        <AlertTriangle size={16} />
        <span><b>Human oversight required</b> — {isMockMode() ? "Decisions are sent to the mock API (MSW), not to the real audit log. " : "Each decision is recorded in the immutable audit log. "}Shortcuts: A / R / E.</span>
      </div>

      <div className="review-layout">
        <section className="panel queue-panel">
          <div className="panel-head">
            <div>
              <h3>Pending review <span className="count-badge">{sorted.length}</span></h3>
              <p>Sorted by uncertainty score</p>
            </div>
            <button className="icon-button" aria-label="Filter"><Filter size={16} /></button>
          </div>

          {isLoading && <div className="empty-state"><b>Loading queue…</b></div>}
          {isError && (
            <div className="empty-state">
              <AlertTriangle size={26} />
              <b>Impossible de charger la file</b>
              <button className="btn secondary" onClick={() => refetch()}>Réessayer</button>
            </div>
          )}
          {!isLoading && !isError && sorted.length === 0 && (
            <div className="empty-state">
              <Check size={26} />
              <b>Nothing to review</b>
              <span>All pending transactions have been processed.</span>
            </div>
          )}
          {sorted.map((t) => (
            <button key={t.id} className={`queue-item ${tx?.id === t.id ? "selected" : ""}`} onClick={() => setSelected(t.id)}>
              <div className="queue-item-top">
                <b className="mono">{t.id}</b>
                <span className="uncertainty-tag">{Math.round(t.uncertainty * 100)}% uncertain</span>
              </div>
              <div className="queue-customer">{t.customer} <span>· {money(t.amount, t.currency)}</span></div>
              <div className="queue-meta">
                <span>{t.merchant}</span>
                <span><Clock3 size={12} /> SLA {t.slaMinutes}m</span>
              </div>
            </button>
          ))}
        </section>

        {tx ? (
          <section className="panel detail-panel">
            <div className="panel-head">
              <div>
                <div className="eyebrow">TRANSACTION DETAILS</div>
                <h3 className="mono">{tx.id}</h3>
              </div>
              <Status value={tx.decision} />
            </div>

            <div className="risk-summary">
              <div><small>MODEL RISK SCORE</small><strong>{Math.round(tx.score * 100)}<i>%</i></strong><span>Prediction probability</span></div>
              <div className="risk-divider" />
              <div><small>UNCERTAINTY</small><strong className="orange-text">{Math.round(tx.uncertainty * 100)}<i>%</i></strong><span>Model uncertainty score</span></div>
            </div>

            {tx.interval && (
              <p className="interval-note">
                Interval {tx.interval[0].toFixed(2)} – {tx.interval[1].toFixed(2)} : fréquence réelle de fraude parmi les transactions de score comparable (lot de calibration). Ce n'est pas un intervalle de confiance sur le score.
              </p>
            )}

            <div className="detail-section">
              <h4>Transaction context</h4>
              <div className="detail-grid">
                {([["Customer", tx.customer], ["Amount", money(tx.amount, tx.currency)], ["Channel", tx.channel], ["Merchant category", tx.merchant], ["Country", tx.country], ["Model version", tx.modelVersion], ...(tx.hour !== undefined ? [["Hour", `${tx.hour}h`]] : []), ...(tx.client?.accountAgeDays !== undefined ? [["Account age", `${tx.client.accountAgeDays} days`]] : []), ...(tx.client?.totalTransactions !== undefined ? [["Past transactions", String(tx.client.totalTransactions)]] : []), ...(tx.client?.fraudHistory !== undefined ? [["Fraud history", String(tx.client.fraudHistory)]] : [])] as string[][]).map(([k, v]) => (
                  <div key={k}><small>{k}</small><b>{v}</b></div>
                ))}
              </div>
            </div>

            <div className="detail-section">
              <div className="section-title"><h4>SHAP feature contributions</h4><span>Local explanation · log-odds{isMockMode() ? " · demo" : ""}</span></div>
              {tx.shap.length === 0 && <p className="interval-note">Aucune explication SHAP fournie pour cette transaction.</p>}
              {tx.shap.map((s) => (
                <div className="shap-row" key={s.feature}>
                  <span>{s.feature}</span>
                  <div className="shap-track"><i className={s.value > 0 ? "shap-positive" : "shap-negative"} style={{ width: `${(Math.abs(s.value) / maxShap) * 100}%` }} /></div>
                  <b className={s.value > 0 ? "red-text" : "green-text"}>{s.value > 0 ? "+" : ""}{s.value.toFixed(2)}</b>
                </div>
              ))}
              <div className="shap-legend"><span><i className="red" />Toward fraud</span><span><i className="green" />Toward legitimate</span></div>
            </div>

            <div className="detail-section">
              <label className="field-label" htmlFor="review-note">Reviewer comment</label>
              <textarea id="review-note" value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Add context for your decision…" />
            </div>

            <div className="review-actions">
              <button className="btn success" onClick={() => decide("APPROVE")}><Check size={15} /> Approve <kbd>A</kbd></button>
              <button className="btn danger" onClick={() => decide("REJECT")}><ShieldAlert size={15} /> Reject <kbd>R</kbd></button>
              <button className="btn secondary" onClick={() => decide("ESCALATE")}><ArrowUpRight size={15} /> Escalate <kbd>E</kbd></button>
            </div>
            <p className="audit-note"><ShieldCheck size={13} /> Human decisions are recorded in the audit log.</p>
          </section>
        ) : (
          <section className="panel empty-state">
            <CircleDot size={28} />
            <b>{sorted.length === 0 && !isLoading ? "Queue is empty" : "Select a transaction"}</b>
          </section>
        )}
      </div>
    </>
  );
}