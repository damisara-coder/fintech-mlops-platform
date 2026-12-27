import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Activity, AlertTriangle, ArrowRight, Clock3, Cpu, RefreshCw, ShieldAlert, Sparkles, Zap } from "lucide-react";
import { isMockMode } from "../api/client";
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageTitle, Status } from "../components/ui";
import Metric from "../components/Metric";
import { money } from "../utils/format";
import { fetchKpis } from "../api/dashboard";
import { useLiveFeed, type FeedStatus } from "../hooks/useLiveFeed";
import type { Transaction } from "../types";

const nf = new Intl.NumberFormat("en-US");
const FEED_LABEL: Record<FeedStatus, string> = { connecting: "CONNECTING", live: "LIVE", polling: "POLLING" };

function TransactionTable({ rows }: { rows: Transaction[] }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr><th>TRANSACTION ID</th><th>CUSTOMER</th><th>AMOUNT</th><th>RISK SCORE</th><th>UNCERTAINTY</th><th>DECISION</th><th>MODEL</th></tr>
        </thead>
        <tbody>
          {rows.map((t) => (
            <tr key={t.id}>
              <td className="mono">{t.id}</td>
              <td>{t.customer}</td>
              <td className="amount">{money(t.amount, t.currency)}</td>
              <td>
                <div className="score-cell">
                  <span>{Math.round(t.score * 100)}%</span>
                  <div className="mini-track"><i style={{ width: `${t.score * 100}%` }} /></div>
                </div>
              </td>
              <td>{Math.round(t.uncertainty * 100)}%</td>
              <td><Status value={t.decision} /></td>
              <td className="mono muted">{t.modelVersion}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Dashboard() {
  const { data: kpis, isLoading, isError, isFetching, refetch } = useQuery({
    queryKey: ["dashboard-kpis"],
    queryFn: fetchKpis,
    refetchInterval: 15000,
  });
  const feed = useLiveFeed();

  const today = new Date().toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }).toUpperCase();
  const dash = "—";

  const refresh = async () => {
    const res = await refetch();
    if (res.isError) toast.error("Impossible d'actualiser le dashboard.");
    else toast.success("Dashboard actualisé");
  };

  // Graphiques : l'API n'expose ni tendance ni répartition. On les construit à partir des transactions
  // reçues pendant cette session (WebSocket / polling), et on le dit sur l'écran.
  const history = feed.history;
  const count = (d: Transaction["decision"]) => history.filter((t) => t.decision === d).length;
  const breakdown = [
    { name: "Approved", value: count("APPROVED"), color: "#24c995" },
    { name: "Blocked", value: count("BLOCKED"), color: "#ff647c" },
    { name: "Review", value: count("HUMAN_REVIEW"), color: "#ffb45f" },
  ];
  const trend = [...history].reverse().map((t) => ({
    time: new Date(t.createdAt).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
    risk: Math.round(t.score * 100),
  }));
  const queue = feed.pending ?? kpis?.human_review_queue;
  const mlAboveTarget = kpis ? kpis.ml_latency_p95 > kpis.ml_latency_target : false;

  return (
    <>
      <PageTitle
        eyebrow={`OVERVIEW / ${today}`}
        title="Risk overview"
        desc="Monitor transaction activity, model decisions and operational signals."
        action={
          <button className="btn secondary" onClick={refresh} disabled={isFetching}>
            <RefreshCw size={15} /> {isFetching ? "Refreshing…" : "Refresh data"}
          </button>
        }
      />

      {isError ? (
        <div className="demo-banner">
          <AlertTriangle size={16} />
          <span><b>Données indisponibles</b> — Impossible de joindre l'API des KPI. <button className="text-link" onClick={() => refetch()}>Réessayer</button></span>
        </div>
      ) : isMockMode() ? (
        <div className="demo-banner">
          <Sparkles size={16} />
          <span><b>Demo data</b> — KPI and live feed come from the mock API (MSW). They are illustrative, not production metrics.</span>
        </div>
      ) : null}

      <section className="metrics-grid">
        <Metric label="Transactions · 24h" value={kpis ? nf.format(kpis.transactions_24h) : dash} change={kpis?.transactions_trend ?? dash} detail="last 24 hours" icon={Activity} />
        <Metric label="Blocked transactions" value={kpis ? nf.format(kpis.blocked_fraud) : dash} change={kpis?.blocked_ratio ?? dash} detail="blocked as fraud" icon={ShieldAlert} tone="red" />
        <Metric label="Human review queue" value={queue !== undefined ? String(queue) : dash} change={kpis?.human_review_trend ?? dash} detail="awaiting decision" icon={Clock3} tone="orange" />
        <Metric label="ML latency · p95" value={kpis ? `${kpis.ml_latency_p95} ms` : dash} change={kpis ? `target ${kpis.ml_latency_target} ms` : dash} detail={kpis ? (mlAboveTarget ? "above target" : "within target") : "loading"} icon={Zap} tone="cyan" />
        <Metric label="Active pods" value={kpis?.pods_running ?? dash} change={kpis?.hpa_status ?? dash} detail="autoscaling (HPA)" icon={Cpu} tone="green" />
      </section>

      <div className="dashboard-grid">
        <section className="panel chart-panel">
          <div className="panel-head">
            <div><h3>Risk activity</h3><p>Risk score of the latest transactions · this session</p></div>
            <span className="select-like">{history.length} tx</span>
          </div>
          <div className="chart-wrap">
            {history.length === 0 ? (
              <div className="empty-state"><b>{isLoading ? "Loading…" : "Waiting for transactions…"}</b></div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trend}>
                  <defs>
                    <linearGradient id="riskFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#756bff" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#756bff" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#202a40" vertical={false} />
                  <XAxis dataKey="time" tick={{ fill: "#77839c", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <YAxis domain={[0, 100]} tick={{ fill: "#77839c", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ background: "#121b2d", border: "1px solid #29344a", borderRadius: 10, color: "#fff" }} />
                  <Area type="monotone" dataKey="risk" stroke="#8278ff" strokeWidth={2.5} fill="url(#riskFill)" />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>

        <section className="panel decision-panel">
          <div className="panel-head">
            <div><h3>Decision breakdown</h3><p>Outcomes of the transactions received this session</p></div>
          </div>
          <div className="donut-wrap">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={breakdown} dataKey="value" innerRadius={64} outerRadius={86} paddingAngle={4} stroke="none">
                  {breakdown.map((b) => <Cell key={b.name} fill={b.color} />)}
                </Pie>
                <Tooltip contentStyle={{ background: "#121b2d", border: "1px solid #29344a", borderRadius: 10 }} />
              </PieChart>
            </ResponsiveContainer>
            <div className="donut-center">
              <b>{history.length}</b>
              <small>Session TX</small>
            </div>
          </div>
          <div className="legend">
            <span><i className="green" />Approved <b>{breakdown[0].value}</b></span>
            <span><i className="red" />Blocked <b>{breakdown[1].value}</b></span>
            <span><i className="orange" />Review <b>{breakdown[2].value}</b></span>
          </div>
        </section>
      </div>

      <section className="panel table-panel">
        <div className="panel-head">
          <div><h3>Live transactions</h3><p>Latest activity across the platform</p></div>
          <span className="live-label"><i /> {FEED_LABEL[feed.status]}</span>
          <Link className="text-link" to="/review">View review queue <ArrowRight size={14} /></Link>
        </div>
        {feed.items.length === 0 ? (
          <div className="empty-state"><b>Waiting for transactions…</b></div>
        ) : (
          <TransactionTable rows={feed.items} />
        )}
      </section>
    </>
  );
}
