import { api } from "./client";

/**
 * Exports de P2 (ml-research/artifacts/), servis par la Gateway :
 *   GET /api/v1/analytics/umap?method=umap|tsne|pca&dimensions=2|3   → projection_{méthode}_{n}d.json
 *   GET /api/v1/analytics/benchmark                                  → stat_validation.json (benchmark + tests statistiques)
 *   GET /api/v1/analytics/shap-global                                → shap_global.json
 *   GET /api/v1/analytics/uncertainty                                → uncertainty.json
 * En mode simulé, le faux backend (MSW) renvoie les mêmes fichiers, copiés dans public/analytics/.
 * Restent en fichiers statiques (pas d'endpoint) : manifest.json, projections/projections_index.json, figures/*.png.
 * Si l'artefact n'est pas monté, l'API répond 200 avec { notice: "..." } : l'écran affiche alors « non fourni ».
 */
const BASE = `${import.meta.env.BASE_URL}analytics/`;
export const analyticsUrl = (file: string) => BASE + file;

export type DataSource = "demo" | "real";
export type Manifest = { umap: DataSource; benchmark: DataSource; shap: DataSource; uncertainty: DataSource };

async function getStatic(file: string): Promise<Response> {
  const res = await fetch(BASE + file, { cache: "no-store" });
  if (!res.ok) throw new Error(`${file} non fourni`);
  return res;
}

export async function fetchManifest(): Promise<Manifest> {
  try {
    const m = (await (await getStatic("manifest.json")).json()) as Partial<Manifest>;
    return { umap: m.umap ?? "demo", benchmark: m.benchmark ?? "demo", shap: m.shap ?? "demo", uncertainty: m.uncertainty ?? "demo" };
  } catch {
    // sans manifest, on considère que ce sont des données de démonstration
    return { umap: "demo", benchmark: "demo", shap: "demo", uncertainty: "demo" };
  }
}

/**
 * Lit un export de P2 par l'API ; si l'API échoue ou répond { notice } (artefact non monté dans le conteneur du service),
 * se rabat sur la copie statique livrée avec le frontend (public/analytics/, mêmes fichiers de P2).
 */
async function getAnalytics<T>(apiPath: string, staticFile: string, isValid: (d: T) => boolean, what: string, params?: Record<string, string | number>): Promise<T> {
  let apiData: T | undefined;
  let apiError: unknown;
  try {
    const { data } = params ? await api.get<T>(apiPath, { params }) : await api.get<T>(apiPath);
    if (isValid(data)) return data;
    apiData = data;
  } catch (e) {
    apiError = e;
  }
  try {
    const data = (await (await getStatic(staticFile)).json()) as T;
    if (isValid(data)) {
      console.info(`[analytics] ${what} : API indisponible ou artefact non monté, copie statique utilisée (${staticFile}).`);
      return data;
    }
  } catch {
    // pas de copie statique non plus
  }
  if (apiError instanceof Error) throw apiError;
  throw notMounted(apiData, what);
}

/** Message d'erreur quand l'API répond avec { notice } au lieu de l'artefact. */
const notMounted = (data: unknown, what: string) => {
  const notice = (data as { notice?: string } | null)?.notice;
  return new Error(notice ? `${what} : ${notice}` : `${what} : format invalide`);
};

// ---------- Projections (UMAP / t-SNE / PCA) ----------
export type ProjMethod = "umap" | "tsne" | "pca";
export type ProjDim = 2 | 3;
export type ProjLabel = "legitimate" | "fraud" | "uncertain";
export interface ProjectionPoint { tx_id: string; x: number; y: number; z?: number; label: ProjLabel; true_class?: number; p?: number; u?: number }
export interface Projection { method: string; dimensions: number; total_points: number; points: ProjectionPoint[] }

const validProjection = (d: Projection | undefined) => {
  const first = d?.points?.[0];
  return Array.isArray(d?.points) && d.points.length > 0 && typeof first?.x === "number" && typeof first?.y === "number";
};

export async function fetchProjection(method: ProjMethod, dim: ProjDim): Promise<Projection> {
  const d = await getAnalytics<Projection>(
    "/api/v1/analytics/umap", `projections/projection_${method}_${dim}d.json`, validProjection,
    `projection ${method} ${dim}D (points avec x, y, label attendus)`, { method, dimensions: dim },
  );
  if (dim === 3 && typeof d.points[0].z !== "number") throw new Error(`projection ${method} 3D : coordonnée z manquante`);
  return d;
}

export interface ProjectionsIndex {
  sampling: { n_total: number; n_frauds: number; n_uncertain: number; share_frauds_in_sample: number; share_frauds_in_population: number; note?: string };
  neighbour_fraud_share: Record<string, string | number>[];
  caveats: string[];
}
export async function fetchProjectionsIndex(): Promise<ProjectionsIndex> {
  return (await getStatic("projections/projections_index.json")).json();
}

// ---------- Benchmark et validation statistique (stat_validation.json, protocole 10×5) ----------
export interface MeanStd { mean: number; std: number }
export interface BenchmarkRow {
  model: string;
  prAuc: MeanStd; rocAuc: MeanStd; f1: MeanStd; mcc: MeanStd; brier: MeanStd;
  latencyP95?: number; meanRankPrAuc?: number; isChampion: boolean;
}

type Descriptive = Record<string, { mean: number; std: number; mean_rank?: number }>;
export interface StatValidation {
  models: Record<string, string>;
  champion: { name: string; steps?: string[]; excluded?: Record<string, string> };
  results: Record<string, { descriptive: Descriptive }>;
  ui_panel: {
    friedman: { chi2: number; df: number; p: number; kendall_w: number };
    holm_applied: boolean;
    cohen_dz_vs_closest_competitor: number;
    champion_ci95_roc_auc: [number, number];
    champion_ci95_pr_auc: [number, number];
    wilcoxon_vs_champion: { vs: string; p_holm: number; significant: boolean }[];
    benchmark: { name: string; is_champion: boolean; latency_p95_ms?: number; mean_rank_pr_auc?: number }[];
  };
  protocol?: { n_splits: number; n_repeats: number; n_blocks: number };
  limits?: string[];
}

export async function fetchStatValidation(): Promise<StatValidation> {
  return getAnalytics<StatValidation>(
    "/api/v1/analytics/benchmark", "stat_validation.json",
    (d) => !!d?.ui_panel?.friedman && Array.isArray(d.ui_panel.benchmark), "stat_validation.json (panneau ui_panel attendu)",
  );
}

const stat = (d: Descriptive | undefined, key: string): MeanStd => ({ mean: d?.[key]?.mean ?? NaN, std: d?.[key]?.std ?? NaN });

/**
 * Tableau du benchmark : moyennes ± écarts-types du protocole 10×5 (les mêmes données que les tests de Friedman et de Wilcoxon),
 * latence p95 et rang moyen. Une valeur absente reste NaN / undefined : on n'invente jamais de chiffre.
 */
export function buildBenchmark(sv: StatValidation): BenchmarkRow[] {
  const extra = new Map(sv.ui_panel.benchmark.map((b) => [b.name, b]));
  return Object.entries(sv.models ?? {}).map(([key, name]) => {
    const e = extra.get(name);
    const prDesc = sv.results.pr_auc?.descriptive;
    return {
      model: name,
      prAuc: stat(prDesc, key),
      rocAuc: stat(sv.results.roc_auc?.descriptive, key),
      f1: stat(sv.results.f1?.descriptive, key),
      mcc: stat(sv.results.mcc?.descriptive, key),
      brier: stat(sv.results.brier?.descriptive, key),
      latencyP95: e?.latency_p95_ms,
      meanRankPrAuc: prDesc?.[key]?.mean_rank ?? e?.mean_rank_pr_auc,
      isChampion: e?.is_champion ?? false,
    };
  });
}

// ---------- SHAP global ----------
export interface ShapFeature { variable: string; mean_abs_shap: number; share_pct: number }
export async function fetchShap(): Promise<{ units: string; n: number; features: ShapFeature[] }> {
  const d = await getAnalytics<{ units?: string; n_transactions?: number; table?: Record<string, number | string>[] }>(
    "/api/v1/analytics/shap-global", "shap_global.json", (x) => Array.isArray(x?.table), "shap_global.json (liste « table » attendue)",
  );
  const features = (d.table ?? [])
    .map((r) => ({ variable: String(r.variable), mean_abs_shap: Number(r.mean_abs_shap), share_pct: Number(r["part_%"]) }))
    .sort((a, b) => b.mean_abs_shap - a.mean_abs_shap);
  return { units: d.units ?? "", n: d.n_transactions ?? 0, features };
}

// ---------- Incertitude (valeurs MESURÉES sur le lot de test, jamais les cibles) ----------
export interface Coverage { classe: string; n: number; observed: number; lo: number; hi: number; target: number; p: number; respected: boolean }
export interface UncertaintyData {
  model: string;
  calibrationMethod: string;
  review: number; n: number; reviewRate: number; reviewRateCi: [number, number];
  baseErr: number; baseErrInReview: number; errorsCaptured: number; errorsCapturedCi: [number, number];
  autoErrorRate: number; baselineErrorRate: number;
  nFraud: number; fraudApproved: number; fraudBlocked: number; fraudReview: number;
  auc: number; aucCi: [number, number];
  coverage: Coverage[];
  limits: string[];
}
export async function fetchUncertainty(): Promise<UncertaintyData> {
  const u = await getAnalytics<Record<string, any>>(
    "/api/v1/analytics/uncertainty", "uncertainty.json",
    (x) => Array.isArray(x?.expected_performance?.test_one_shot?.coverage), "uncertainty.json (expected_performance.test_one_shot attendu)",
  );
  const t = u.expected_performance.test_one_shot;
  return {
    model: String(u.model?.name ?? "—"),
    calibrationMethod: String(u.calibration?.method ?? "—"),
    review: t.review, n: t.n, reviewRate: t.review_rate, reviewRateCi: t.review_rate_ci95,
    baseErr: t.base_err, baseErrInReview: t.base_err_in_review, errorsCaptured: t.errors_captured, errorsCapturedCi: t.errors_captured_ci95,
    autoErrorRate: t.auto_error_rate, baselineErrorRate: t.baseline_error_rate,
    nFraud: t.n_fraud, fraudApproved: t.fraud_approved, fraudBlocked: t.fraud_blocked, fraudReview: t.fraud_review,
    auc: t.auc_uncertainty_vs_errors[0], aucCi: [t.auc_uncertainty_vs_errors[1], t.auc_uncertainty_vs_errors[2]],
    coverage: t.coverage.map((c: Record<string, number | string | boolean>) => ({
      classe: String(c["classe"]), n: Number(c["n"]), observed: Number(c["couverture observée"]), lo: Number(c["IC95 bas"]), hi: Number(c["IC95 haut"]),
      target: Number(c["couverture visée (>=)"]), p: Number(c["p (couverture trop basse)"]), respected: Boolean(c["garantie respectée"]),
    })),
    limits: Array.isArray(u.limits) ? u.limits : [],
  };
}
