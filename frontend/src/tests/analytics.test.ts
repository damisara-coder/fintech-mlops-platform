import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { buildBenchmark, fetchManifest, fetchProjection, fetchShap, fetchStatValidation, fetchUncertainty, type StatValidation } from "../api/analytics";

vi.mock("../api/client", () => ({ api: { get: vi.fn(), post: vi.fn() }, isMockMode: () => true }));

// Extrait réduit du format réel de ml-research/artifacts/stat_validation.json
const STAT: StatValidation = {
  models: { gb: "XGBoost", svm: "SVM (RBF)" },
  champion: { name: "XGBoost" },
  protocol: { n_splits: 10, n_repeats: 5, n_blocks: 50 },
  results: {
    pr_auc: { descriptive: { gb: { mean: 0.8356, std: 0.0748, mean_rank: 1.7 }, svm: { mean: 0.7539, std: 0.0947, mean_rank: 4.12 } } },
    roc_auc: { descriptive: { gb: { mean: 0.9813, std: 0.016 }, svm: { mean: 0.9649, std: 0.02 } } },
    f1: { descriptive: { gb: { mean: 0.8497, std: 0.05 } } }, // SVM absent : doit rester NaN
    mcc: { descriptive: { gb: { mean: 0.8544, std: 0.05 }, svm: { mean: 0.75, std: 0.05 } } },
    brier: { descriptive: { gb: { mean: 0.000416, std: 0.0001 }, svm: { mean: 0.0007, std: 0.0001 } } },
  },
  ui_panel: {
    friedman: { chi2: 107.6, df: 4, p: 1e-22, kendall_w: 0.54 },
    holm_applied: true,
    cohen_dz_vs_closest_competitor: 0.22,
    champion_ci95_roc_auc: [0.977, 0.985],
    champion_ci95_pr_auc: [0.813, 0.855],
    wilcoxon_vs_champion: [{ vs: "SVM (RBF)", p_holm: 0.0001, significant: true }],
    benchmark: [{ name: "XGBoost", is_champion: true, latency_p95_ms: 13.43, mean_rank_pr_auc: 1.7 }, { name: "SVM (RBF)", is_champion: false }],
  },
};

describe("exports ML Analytics (API /api/v1/analytics/*)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 404 }))); // par défaut : pas de copie statique
  });
  afterEach(() => vi.unstubAllGlobals());

  it("construit le benchmark à partir du protocole 10×5 (moyennes ± écarts-types, latence, rang, champion)", () => {
    const rows = buildBenchmark(STAT);
    expect(rows.map((r) => r.model)).toEqual(["XGBoost", "SVM (RBF)"]);
    expect(rows[0]).toMatchObject({ isChampion: true, latencyP95: 13.43, meanRankPrAuc: 1.7 });
    expect(rows[0].prAuc).toEqual({ mean: 0.8356, std: 0.0748 });
    expect(rows[1].isChampion).toBe(false);
    expect(rows[1].latencyP95).toBeUndefined(); // jamais de latence inventée
    expect(Number.isNaN(rows[1].f1.mean)).toBe(true); // valeur absente → NaN, jamais 0
  });

  it("appelle GET /api/v1/analytics/benchmark et refuse une réponse sans panneau ui_panel (artefact non monté)", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: STAT });
    await expect(fetchStatValidation()).resolves.toMatchObject({ champion: { name: "XGBoost" } });
    expect(api.get).toHaveBeenCalledWith("/api/v1/analytics/benchmark");

    vi.mocked(api.get).mockResolvedValue({ data: { notice: "Artefact stat_validation.json non monté dans cet environnement." } });
    await expect(fetchStatValidation()).rejects.toThrow("non monté");
  });

  it("demande la bonne projection (méthode et dimension) et valide ses points", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: { method: "TSNE", dimensions: 3, total_points: 1, points: [{ tx_id: "TX-1", x: 1, y: 2, z: 3, label: "fraud" }] } });
    const proj = await fetchProjection("tsne", 3);
    expect(api.get).toHaveBeenCalledWith("/api/v1/analytics/umap", { params: { method: "tsne", dimensions: 3 } });
    expect(proj.points).toHaveLength(1);
  });

  it("refuse une projection vide (artefact non monté), sans coordonnées, ou une 3D sans z", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: { points: [], notice: "Artefact non monté dans cet environnement." } });
    await expect(fetchProjection("umap", 2)).rejects.toThrow("non monté");

    vi.mocked(api.get).mockResolvedValue({ data: { points: [{ tx_id: "TX-1", x: 1, y: 2, label: "fraud" }] } });
    await expect(fetchProjection("pca", 3)).rejects.toThrow("coordonnée z");
  });

  it("trie le SHAP global par importance décroissante", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: { units: "log-odds", n_transactions: 10, table: [{ variable: "V1", mean_abs_shap: 0.1, "part_%": 1 }, { variable: "V4", mean_abs_shap: 1.07, "part_%": 14.4 }] } });
    const shap = await fetchShap();
    expect(api.get).toHaveBeenCalledWith("/api/v1/analytics/shap-global");
    expect(shap.features.map((f) => f.variable)).toEqual(["V4", "V1"]);
    expect(shap.features[0].share_pct).toBe(14.4);
  });

  it("lit les valeurs MESURÉES de uncertainty.json (couverture des fraudes observée et visée)", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: {
      model: { name: "XGBoost" }, calibration: { method: "platt" }, limits: ["limite 1"],
      expected_performance: { test_one_shot: {
        n: 56746, review: 123, review_rate: 0.00217, review_rate_ci95: [0.0018, 0.0026], base_err: 29, base_err_in_review: 13, errors_captured: 0.448, errors_captured_ci95: [0.26, 0.64],
        auto_error_rate: 0.00028, baseline_error_rate: 0.00051, n_fraud: 95, fraud_approved: 15, fraud_blocked: 60, fraud_review: 20, auc_uncertainty_vs_errors: [0.895, 0.823, 0.956],
        coverage: [{ classe: "fraudes", n: 95, "couverture observée": 0.6316, "IC95 bas": 0.5264, "IC95 haut": 0.7283, "couverture visée (>=)": 0.75, "p (couverture trop basse)": 0.0316, "garantie respectée": false }],
      } },
    } });
    const u = await fetchUncertainty();
    expect(api.get).toHaveBeenCalledWith("/api/v1/analytics/uncertainty");
    expect(u.coverage[0]).toMatchObject({ classe: "fraudes", observed: 0.6316, target: 0.75, respected: false });
    expect(u.review).toBe(123);
    expect(u.aucCi).toEqual([0.823, 0.956]);
  });

  it("se rabat sur la copie statique quand l'API répond « artefact non monté » ou tombe en panne", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(STAT), { status: 200 })));

    vi.mocked(api.get).mockResolvedValue({ data: { notice: "Artefact stat_validation.json non monté dans cet environnement." } });
    await expect(fetchStatValidation()).resolves.toMatchObject({ champion: { name: "XGBoost" } });

    vi.mocked(api.get).mockRejectedValue(new Error("Service indisponible"));
    await expect(fetchStatValidation()).resolves.toMatchObject({ champion: { name: "XGBoost" } });
  });

  it("considère les données comme « demo » si manifest.json est absent", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 404 })));
    expect(await fetchManifest()).toEqual({ umap: "demo", benchmark: "demo", shap: "demo", uncertainty: "demo" });
  });
});
