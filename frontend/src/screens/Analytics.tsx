import { lazy, Suspense, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowDown, ArrowUp, Database } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageTitle } from "../components/ui";
import {
  analyticsUrl, buildBenchmark, fetchManifest, fetchProjection, fetchProjectionsIndex, fetchShap, fetchStatValidation, fetchUncertainty,
  type BenchmarkRow, type MeanStd, type ProjDim, type ProjMethod,
} from "../api/analytics";
import "../analytics.css";

// Plotly est lourd : il n'est téléchargé que lorsque le graphique de projection s'affiche.
const UmapPlot = lazy(() => import("../components/analytics/UmapPlot"));

type SortKey = "model" | "prAuc" | "rocAuc" | "f1" | "mcc" | "brier" | "latencyP95" | "meanRankPrAuc";
const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "model", label: "MODEL" }, { key: "prAuc", label: "PR-AUC" }, { key: "rocAuc", label: "ROC-AUC" }, { key: "f1", label: "F1" },
  { key: "mcc", label: "MCC" }, { key: "brier", label: "BRIER" }, { key: "latencyP95", label: "LATENCY P95" }, { key: "meanRankPrAuc", label: "MEAN RANK" },
];
const METHODS: { id: ProjMethod; label: string; indexKey: string }[] = [
  { id: "umap", label: "UMAP", indexKey: "UMAP 2D" }, { id: "tsne", label: "t-SNE", indexKey: "t-SNE 2D" }, { id: "pca", label: "PCA", indexKey: "PCA 2D" },
];

const dash = "—";
const pct = (v: number, d = 1) => `${(v * 100).toFixed(d)} %`;
const ms = (m: MeanStd, d = 3) => (Number.isFinite(m.mean) ? `${m.mean.toFixed(d)} ± ${Number.isFinite(m.std) ? m.std.toFixed(d) : dash}` : dash);
const pValue = (p: number) => (p < 0.001 ? "< 0.001" : p.toFixed(3));
const tooltipStyle = { background: "#121b2d", border: "1px solid #29344a", borderRadius: 10 };

function sortValue(r: BenchmarkRow, key: SortKey): number | string {
  if (key === "model") return r.model;
  if (key === "latencyP95" || key === "meanRankPrAuc") return r[key] ?? Number.NaN;
  return r[key].mean;
}

function SourcePill({ demo }: { demo: boolean }) {
  return demo ? <span className="demo-pill">DONNÉES DE DÉMONSTRATION</span> : <span className="source-pill live">EXPORT P2</span>;
}

function Missing({ what, error }: { what: string; error: unknown }) {
  return (
    <div className="empty-state small">
      <b>{what} non fourni</b>
      <span>{error instanceof Error ? error.message : "Fichier introuvable."}</span>
    </div>
  );
}

export default function Analytics() {
  const manifest = useQuery({ queryKey: ["analytics-manifest"], queryFn: fetchManifest });
  const stat = useQuery({ queryKey: ["analytics-stat"], queryFn: fetchStatValidation });
  // Le benchmark est calculé à partir de stat_validation.json (protocole 10×5, le même que les tests statistiques).
  const bench = { data: useMemo(() => (stat.data ? buildBenchmark(stat.data) : undefined), [stat.data]), isLoading: stat.isLoading, isError: stat.isError, error: stat.error };
  const shap = useQuery({ queryKey: ["analytics-shap"], queryFn: fetchShap });
  const unc = useQuery({ queryKey: ["analytics-uncertainty"], queryFn: fetchUncertainty });
  const index = useQuery({ queryKey: ["analytics-proj-index"], queryFn: fetchProjectionsIndex });

  const [method, setMethod] = useState<ProjMethod>("umap");
  const [dim, setDim] = useState<ProjDim>(2);
  const proj = useQuery({ queryKey: ["analytics-projection", method, dim], queryFn: () => fetchProjection(method, dim) });

  const [sort, setSort] = useState<{ key: SortKey; dir: "asc" | "desc" }>({ key: "prAuc", dir: "desc" });

  const src = manifest.data ?? { umap: "demo", benchmark: "demo", shap: "demo", uncertainty: "demo" };
  const anyDemo = Object.values(src).includes("demo");

  const rows = useMemo(() => {
    const list = [...(bench.data ?? [])];
    list.sort((a, b) => {
      const va = sortValue(a, sort.key), vb = sortValue(b, sort.key);
      const cmp = typeof va === "string" && typeof vb === "string" ? va.localeCompare(vb) : Number(va) - Number(vb);
      return sort.dir === "asc" ? cmp : -cmp;
    });
    return list;
  }, [bench.data, sort]);

  // Le champion n'est affiché que si les résultats sont validés (non démo).
  const champion = src.benchmark === "real" ? bench.data?.find((r) => r.isChampion) : undefined;
  const fraud = unc.data?.coverage.find((c) => c.classe === "fraudes");
  const methodMeta = METHODS.find((m) => m.id === method)!;
  const neighbours = index.data?.neighbour_fraud_share ?? [];

  const toggleSort = (key: SortKey) =>
    setSort((s) => (s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: key === "model" || key === "brier" || key === "latencyP95" || key === "meanRankPrAuc" ? "asc" : "desc" }));

  const ui = stat.data?.ui_panel;

  return (
    <>
      <PageTitle eyebrow="MODEL INTELLIGENCE / EXPLAINABILITY" title="ML Analytics" desc="Explore model performance, statistical validation, uncertainty and feature importance." />

      {anyDemo ? (
        <div className="demo-banner">
          <AlertTriangle size={16} />
          <span><b>Données de démonstration</b> — Placeholder, données P2 en attente. Ces valeurs ne sont pas des résultats réels et seront remplacées par les exports validés.</span>
        </div>
      ) : (
        <div className="demo-banner">
          <Database size={16} />
          <span><b>Exports de P2</b> — Modèle champion {unc.data?.model ?? dash}. Les mesures d'incertitude viennent du lot de test, évalué une seule fois ; ce sont des valeurs mesurées, pas des cibles.</span>
        </div>
      )}

      <div className="analytics-metrics four">
        <div className="metric-card">
          <span>Champion model</span>
          <b className="metric-value">{champion?.model ?? "Pending P2"}</b>
          <small>{champion ? `PR-AUC ${ms(champion.prAuc, 3)} (CV)` : "Not yet validated"}</small>
        </div>
        <div className="metric-card">
          <span>Review rate</span>
          <b className="metric-value">{unc.data ? pct(unc.data.reviewRate, 2) : dash}</b>
          <small>{unc.data ? `${unc.data.review} / ${unc.data.n.toLocaleString("fr-FR")} transactions (IC 95 % ${pct(unc.data.reviewRateCi[0], 2)} – ${pct(unc.data.reviewRateCi[1], 2)})` : "Measured on the test set"}</small>
        </div>
        <div className="metric-card">
          <span>Model errors avoided</span>
          <b className="metric-value">{unc.data ? pct(unc.data.errorsCaptured, 0) : dash}</b>
          <small>{unc.data ? `${unc.data.baseErrInReview} sur ${unc.data.baseErr} erreurs (IC 95 % ${pct(unc.data.errorsCapturedCi[0], 0)} – ${pct(unc.data.errorsCapturedCi[1], 0)})` : "Measured on the test set"}</small>
        </div>
        <div className="metric-card">
          <span>Fraud coverage</span>
          <b className={`metric-value ${fraud && !fraud.respected ? "warn-text" : ""}`}>{fraud ? pct(fraud.observed, 0) : dash}</b>
          <small>{fraud ? `${pct(fraud.target, 0)} visés, ${pct(fraud.observed, 0)} observés (IC 95 % ${pct(fraud.lo, 0)} – ${pct(fraud.hi, 0)})` : "Measured on the test set"}</small>
        </div>
      </div>

      <div className="dashboard-grid">
        <section className="panel chart-panel">
          <div className="panel-head">
            <div><h3>Algorithm benchmark</h3><p>Mean PR-AUC · repeated cross-validation{stat.data?.protocol ? ` (${stat.data.protocol.n_splits}×${stat.data.protocol.n_repeats})` : ""}</p></div>
            <SourcePill demo={src.benchmark === "demo"} />
          </div>
          {bench.isLoading ? (
            <div className="empty-state small"><b>Loading…</b></div>
          ) : bench.isError ? (
            <Missing what="stat_validation.json" error={bench.error} />
          ) : (
            <div className="chart-wrap">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows.map((r) => ({ model: r.model, value: r.prAuc.mean, champion: r.isChampion && src.benchmark === "real" }))} layout="vertical" margin={{ left: 10 }}>
                  <CartesianGrid stroke="#202a40" horizontal={false} />
                  <XAxis type="number" domain={[0, 1]} tick={{ fill: "#77839c", fontSize: 11 }} axisLine={false} />
                  <YAxis type="category" dataKey="model" width={130} tick={{ fill: "#aab4c8", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={tooltipStyle} formatter={(v) => Number(v).toFixed(4)} />
                  <Bar dataKey="value" name="PR-AUC" radius={[0, 5, 5, 0]}>
                    {rows.map((r) => <Cell key={r.model} fill={r.isChampion && src.benchmark === "real" ? "#8176ff" : "#3c4966"} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="panel chart-panel">
          <div className="panel-head">
            <div><h3>Global feature importance</h3><p>Mean |SHAP value|{shap.data ? ` · ${shap.data.units}` : ""}</p></div>
            <SourcePill demo={src.shap === "demo"} />
          </div>
          {shap.isLoading ? (
            <div className="empty-state small"><b>Loading…</b></div>
          ) : shap.isError ? (
            <Missing what="shap_global.json" error={shap.error} />
          ) : (
            <div className="chart-tall">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={shap.data?.features.slice(0, 12)} layout="vertical" margin={{ left: 0 }}>
                  <CartesianGrid stroke="#202a40" horizontal={false} />
                  <XAxis type="number" tick={{ fill: "#77839c", fontSize: 11 }} axisLine={false} />
                  <YAxis type="category" dataKey="variable" width={60} interval={0} tick={{ fill: "#aab4c8", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={tooltipStyle} formatter={(v) => Number(v).toFixed(3)} />
                  <Bar dataKey="mean_abs_shap" name="Mean |SHAP|" fill="#8176ff" radius={[0, 5, 5, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>
      </div>

      <section className="panel table-panel">
        <div className="panel-head">
          <div><h3>Benchmark details</h3><p>Mean ± standard deviation over the {stat.data?.protocol?.n_blocks ?? "—"} cross-validation blocks · click a column to sort</p></div>
          <SourcePill demo={src.benchmark === "demo"} />
        </div>
        {bench.isError ? (
          <Missing what="stat_validation.json" error={bench.error} />
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  {COLUMNS.map((c) => (
                    <th key={c.key} className="sortable" onClick={() => toggleSort(c.key)}>
                      {c.label}{" "}
                      {sort.key === c.key && (sort.dir === "asc" ? <ArrowUp size={10} /> : <ArrowDown size={10} />)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.model} className={r.isChampion && src.benchmark === "real" ? "champion-row" : undefined}>
                    <td><b>{r.model}</b>{r.isChampion && src.benchmark === "real" && " ★"}</td>
                    <td>{ms(r.prAuc, 4)}</td><td>{ms(r.rocAuc, 4)}</td><td>{ms(r.f1, 4)}</td><td>{ms(r.mcc, 4)}</td><td>{ms(r.brier, 6)}</td>
                    <td>{r.latencyP95 !== undefined ? `${r.latencyP95} ms` : dash}</td>
                    <td>{r.meanRankPrAuc ?? dash}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="interval-note">Moyennes du protocole {stat.data?.protocol ? `${stat.data.protocol.n_splits}×${stat.data.protocol.n_repeats}` : ""} (validation croisée répétée, lot d'entraînement), les mêmes données que les tests de Friedman et de Wilcoxon. Latence p95 mesurée sur le lot de test (modèle seul). Rang moyen sur la PR-AUC : plus il est bas, meilleur est le modèle.</p>
      </section>

      <section className="panel table-panel">
        <div className="panel-head">
          <div><h3>Statistical validation</h3><p>Friedman test, Wilcoxon post-hoc with Holm correction · primary metric PR-AUC</p></div>
          <SourcePill demo={src.benchmark === "demo"} />
        </div>
        {stat.isLoading ? (
          <div className="empty-state small"><b>Loading…</b></div>
        ) : stat.isError || !ui ? (
          <Missing what="stat_validation.json" error={stat.error} />
        ) : (
          <>
            <div className="stat-grid">
              <div><small>Friedman χ²</small><b>{ui.friedman.chi2.toFixed(1)}</b><span>{ui.friedman.df} degrees of freedom · p {pValue(ui.friedman.p)}</span></div>
              <div><small>Kendall W</small><b>{ui.friedman.kendall_w.toFixed(2)}</b><span>Agreement of the rankings across folds</span></div>
              <div><small>{stat.data?.champion.name} · PR-AUC CI 95 %</small><b>{ui.champion_ci95_pr_auc[0].toFixed(3)} – {ui.champion_ci95_pr_auc[1].toFixed(3)}</b><span>ROC-AUC {ui.champion_ci95_roc_auc[0].toFixed(3)} – {ui.champion_ci95_roc_auc[1].toFixed(3)}</span></div>
              <div><small>Effect size (Cohen dz)</small><b>{ui.cohen_dz_vs_closest_competitor.toFixed(2)}</b><span>vs closest competitor (small effect)</span></div>
            </div>
            <div className="table-scroll">
              <table>
                <thead><tr><th>CHAMPION VS</th><th>P (HOLM)</th><th>SIGNIFICANT (α = 0.05)</th></tr></thead>
                <tbody>
                  {ui.wilcoxon_vs_champion.map((w) => (
                    <tr key={w.vs}>
                      <td><b>{w.vs}</b></td>
                      <td className="mono">{pValue(w.p_holm)}</td>
                      <td className={w.significant ? "ok-text" : "warn-text"}>{w.significant ? "Yes · champion is better" : "No · statistically tied"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {stat.data?.champion.steps && (
              <ul className="limit-list">{stat.data.champion.steps.map((s) => <li key={s}>{s}</li>)}</ul>
            )}
            {stat.data?.limits && stat.data.limits.length > 0 && (
              <p className="interval-note">Limites : {stat.data.limits.join(" ")}</p>
            )}
          </>
        )}
      </section>

      <section className="panel table-panel">
        <div className="panel-head">
          <div><h3>Uncertainty (conformal prediction)</h3><p>Measured on the test set, evaluated once · calibration {unc.data?.calibrationMethod ?? dash}</p></div>
          <SourcePill demo={src.uncertainty === "demo"} />
        </div>
        {unc.isLoading ? (
          <div className="empty-state small"><b>Loading…</b></div>
        ) : unc.isError || !unc.data ? (
          <Missing what="uncertainty.json" error={unc.error} />
        ) : (
          <>
            <div className="stat-grid">
              <div><small>Automatic error rate</small><b>{pct(unc.data.autoErrorRate, 3)}</b><span>vs {pct(unc.data.baselineErrorRate, 3)} without human review</span></div>
              <div><small>Frauds auto-approved</small><b>{unc.data.fraudApproved} / {unc.data.nFraud}</b><span>Score too low: invisible to the model</span></div>
              <div><small>Frauds blocked / reviewed</small><b>{unc.data.fraudBlocked} / {unc.data.fraudReview}</b><span>out of {unc.data.nFraud} frauds in the test set</span></div>
              <div><small>AUC of the uncertainty score</small><b>{unc.data.auc.toFixed(2)}</b><span>to spot errors (IC 95 % {unc.data.aucCi[0].toFixed(2)} – {unc.data.aucCi[1].toFixed(2)})</span></div>
            </div>
            <div className="table-scroll">
              <table>
                <thead><tr><th>CLASS</th><th>TARGET COVERAGE</th><th>OBSERVED</th><th>IC 95 %</th><th>P (TOO LOW)</th><th>GUARANTEE</th></tr></thead>
                <tbody>
                  {unc.data.coverage.map((c) => (
                    <tr key={c.classe}>
                      <td><b>{c.classe}</b> <span className="muted">n = {c.n.toLocaleString("fr-FR")}</span></td>
                      <td>≥ {pct(c.target, 1)}</td>
                      <td>{pct(c.observed, 2)}</td>
                      <td>{pct(c.lo, 1)} – {pct(c.hi, 1)}</td>
                      <td className="mono">{c.p.toFixed(3)}</td>
                      <td className={c.respected ? "ok-text" : "warn-text"}>{c.respected ? "Respected" : "Not reached"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {fraud && !fraud.respected && (
              <p className="interval-note warn-text">
                Couverture des fraudes : {pct(fraud.target, 0)} visés, {pct(fraud.observed, 0)} observés. L'écart est notable (p = {fraud.p.toFixed(3)}) : ne pas annoncer « {pct(fraud.target, 0)} des fraudes couvertes ».
              </p>
            )}
            <ul className="limit-list">{unc.data.limits.map((l) => <li key={l}>{l}</li>)}</ul>
            <div className="fig-grid">
              <figure><img src={analyticsUrl("figures/fig_calibration.png")} alt="Calibration curve produced by P2" /><figcaption>Calibration — figure produite par P2 (notebook P2.6)</figcaption></figure>
              <figure><img src={analyticsUrl("figures/fig_erreur_vs_incertitude.png")} alt="Error rate by uncertainty produced by P2" /><figcaption>Taux d'erreur selon l'incertitude — figure produite par P2 (valeurs dans le notebook, section 9)</figcaption></figure>
            </div>
          </>
        )}
      </section>

      <section className="panel umap-panel">
        <div className="panel-head">
          <div><h3>Projection of the transactions</h3><p>Drag to zoom (2D) or rotate (3D) · hover for transaction id · click the legend to hide a class</p></div>
          <SourcePill demo={src.umap === "demo"} />
        </div>
        <div className="toggle-row">
          {METHODS.map((m) => (
            <button key={m.id} className={`toggle-btn ${method === m.id ? "active" : ""}`} onClick={() => setMethod(m.id)}>{m.label}</button>
          ))}
          <span className="toggle-sep" />
          {([2, 3] as ProjDim[]).map((d) => (
            <button key={d} className={`toggle-btn ${dim === d ? "active" : ""}`} onClick={() => setDim(d)}>{d}D</button>
          ))}
        </div>
        {proj.isLoading ? (
          <div className="empty-state"><b>Loading projection…</b></div>
        ) : proj.isError ? (
          <Missing what={`projection_${method}_${dim}d.json`} error={proj.error} />
        ) : proj.data ? (
          <Suspense fallback={<div className="empty-state"><Database size={22} /><b>Loading chart engine…</b></div>}>
            <UmapPlot key={`${method}-${dim}`} data={proj.data} />
          </Suspense>
        ) : null}
        {index.data && (
          <>
            <p className="interval-note">
              <b>Échantillon enrichi</b> : {index.data.sampling.n_total.toLocaleString("fr-FR")} transactions du lot de test dont les {index.data.sampling.n_frauds} fraudes et les {index.data.sampling.n_uncertain} cas envoyés en revue, plus des légitimes tirées au hasard. Part de fraudes : {pct(index.data.sampling.share_frauds_in_sample, 2)} dans l'échantillon, {pct(index.data.sampling.share_frauds_in_population, 2)} dans la population : les proportions affichées ne sont pas celles de la production.
            </p>
            <p className="interval-note">{index.data.caveats.join(" ")}</p>
            {neighbours.length > 0 && (
              <div className="table-scroll">
                <table>
                  <thead><tr><th>GROUP</th><th>FRAUD SHARE AMONG NEIGHBOURS · ORIGINAL SPACE</th><th>{methodMeta.indexKey.toUpperCase()}</th></tr></thead>
                  <tbody>
                    {neighbours.map((n) => (
                      <tr key={String(n["group"])}>
                        <td><b>{String(n["group"])}</b></td>
                        <td>{pct(Number(n["espace d'origine"]), 1)}</td>
                        <td>{pct(Number(n[methodMeta.indexKey]), 1)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>
    </>
  );
}
