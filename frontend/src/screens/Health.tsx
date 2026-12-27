import { Activity, AlertTriangle, ArrowRight, Box, RefreshCw, ShieldCheck } from "lucide-react";
import { PageTitle } from "../components/ui";
import { useSystemHealth } from "../hooks/useSystemHealth";
import { isMockMode } from "../api/client";
import type { ServiceStatus } from "../api/health";
import "../health.css";

const dash = "—";
const num = (v: number | undefined, suffix = "") => (v === undefined ? dash : `${v}${suffix}`);
const BIG_LABEL: Record<ServiceStatus, string> = { UP: "All systems operational", DEGRADED: "Degraded performance", DOWN: "Service outage" };
const CLASS: Record<ServiceStatus, string> = { UP: "", DEGRADED: "degraded", DOWN: "down" };

export default function Health() {
  const { data, isLoading, isError, error, refetch, isFetching } = useSystemHealth();

  // Test de l'ErrorBoundary (mode mock uniquement) : ouvrir /health?crash=1
  if (isMockMode() && new URLSearchParams(window.location.search).get("crash") === "1") {
    throw new Error("Erreur de test volontaire (?crash=1)");
  }

  const grafana = (
    <a className="btn secondary" href={import.meta.env.VITE_GRAFANA_URL || "http://localhost:3000"} target="_blank" rel="noopener noreferrer">
      <Activity size={15} /> Open Grafana <ArrowRight size={14} />
    </a>
  );
  const head = (
    <PageTitle eyebrow="INFRASTRUCTURE / OBSERVABILITY" title="System health" desc="Monitor platform availability, pod readiness and model serving signals." action={grafana} />
  );

  if (isLoading) {
    return <>{head}<div className="empty-state"><b>Loading system health…</b></div></>;
  }

  if (isError || !data) {
    return (
      <>
        {head}
        <div className="panel">
          <div className="empty-state">
            <AlertTriangle size={26} color="#ff8492" />
            <b>État du système indisponible</b>
            <span>{error instanceof Error ? error.message : "Impossible de joindre GET /api/v1/system/health."}</span>
            <button className="btn secondary" onClick={() => refetch()} disabled={isFetching}>
              <RefreshCw size={14} /> {isFetching ? "Nouvelle tentative…" : "Réessayer"}
            </button>
          </div>
        </div>
      </>
    );
  }

  const readyCount = data.pods.filter((p) => ["ready", "running"].includes(p.status.toLowerCase())).length;

  return (
    <>
      {head}

      {isMockMode() && (
        <div className="demo-banner">
          <AlertTriangle size={16} />
          <span><b>Données simulées</b> — Ces valeurs viennent du faux backend (MSW), pas de la vraie plateforme. Elles seront remplacées par GET /api/v1/system/health.</span>
        </div>
      )}

      <div className="health-summary">
        <div className={`health-big ${CLASS[data.status]}`}>
          <span className={`pulse-dot ${data.status === "UP" ? "" : data.status === "DOWN" ? "bad" : "warn"}`} />
          {BIG_LABEL[data.status]} <b>{readyCount} / {data.pods.length}</b>
          <small>Pods reporting Ready{isMockMode() ? " · simulated" : ""}</small>
        </div>
        <div className="health-mini"><small>Gateway RPS</small><b>{num(data.gateway_rps)}</b><span>Requests / second</span></div>
        <div className="health-mini"><small>ML latency</small><b>{num(data.ml_latency_ms, " ms")}</b><span>Model serving</span></div>
        <div className="health-mini"><small>Error rate</small><b>{num(data.error_rate_pct, " %")}</b><span>Gateway responses</span></div>
      </div>

      <div className="analytics-metrics">
        <div className="metric-card"><span>Active model</span><b className="metric-value">{data.model_version ?? dash}</b><small>Served by ML Serving</small></div>
        <div className="metric-card"><span>Replicas active</span><b className="metric-value">{num(data.replicas_active)}</b><small>Kubernetes</small></div>
        <div className="metric-card"><span>Gateway p95 latency</span><b className="metric-value">{num(data.p95_latency_ms, " ms")}</b><small>Auto-refresh every 10 s</small></div>
      </div>

      <div className="dashboard-grid">
        <section className="panel table-panel">
          <div className="panel-head">
            <div><h3>Pods</h3><p>Kubernetes readiness by pod</p></div>
            <span className={`source-pill ${isMockMode() ? "mock" : "live"}`}>{isMockMode() ? "MOCK DATA" : "LIVE DATA"}</span>
          </div>
          {data.pods.length === 0 ? (
            <div className="empty-state small"><b>Aucun pod renvoyé par l'API</b></div>
          ) : (
            <div className="table-scroll">
              <table>
                <thead><tr><th>POD</th><th>READY</th><th>STATUS</th></tr></thead>
                <tbody>
                  {data.pods.map((p) => {
                    const ok = ["ready", "running"].includes(p.status.toLowerCase());
                    return (
                      <tr key={p.name}>
                        <td><div className="service-name"><span className="service-icon"><Box size={15} /></span><b className="mono">{p.name}</b></div></td>
                        <td className="mono">{p.ready}</td>
                        <td><span className={`health-status ${ok ? "" : "degraded"}`}><i /> {p.status}</span></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="panel">
          <div className="panel-head"><div><h3>Autoscaling events</h3><p>Latest HPA activity</p></div></div>
          {data.hpa_events.length === 0 ? (
            <div className="empty-state small"><b>Aucun événement</b></div>
          ) : (
            <ul className="hpa-list">
              {data.hpa_events.map((e, i) => (
                <li key={`${e.timestamp}-${i}`}><span>{e.event}</span><small>{e.timestamp}</small></li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="health-note">
        <ShieldCheck size={17} />
        <div>
          <b>Monitoring integration</b>
          <span>CPU/mémoire et Model Registry s'afficheront ici quand une source sera exposée par l'API. Aucune valeur n'est inventée : « — » signifie « non fourni ».</span>
        </div>
      </div>
    </>
  );
}
