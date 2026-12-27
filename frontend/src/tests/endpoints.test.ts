import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { fetchReviewQueue, submitReview } from "../api/review";
import { runSimulation } from "../api/simulate";
import { fetchRecentTransactions } from "../api/dashboard";

vi.mock("../api/client", () => ({ api: { get: vi.fn(), post: vi.fn() }, isMockMode: () => true }));

describe("routes appelées (contrat docs/contracts/openapi-spec.yaml)", () => {
  beforeEach(() => vi.clearAllMocks());

  it("la file de revue vient de GET /api/v1/transactions/human-review", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: [] });
    await expect(fetchReviewQueue()).resolves.toEqual([]);
    expect(api.get).toHaveBeenCalledWith("/api/v1/transactions/human-review");
  });

  it("une décision est envoyée à POST /api/v1/transactions/{id}/review avec APPROVED / REJECTED / ESCALATED", async () => {
    vi.mocked(api.post).mockResolvedValue({ data: { status: "SUCCESS", tx_id: "TX-1", final_decision: "ESCALATED", audit_id: "a-1" } });
    await submitReview("TX-1", "ESCALATE", "Client à rappeler");
    expect(api.post).toHaveBeenCalledWith("/api/v1/transactions/TX-1/review", { decision: "ESCALATED", comment: "Client à rappeler" });

    await submitReview("TX-1", "APPROVE", "");
    expect(vi.mocked(api.post).mock.calls[1][1]).toMatchObject({ decision: "APPROVED" });
    await submitReview("TX-1", "REJECT", "");
    expect(vi.mocked(api.post).mock.calls[2][1]).toMatchObject({ decision: "REJECTED" });
  });

  it("le simulateur appelle POST /api/v1/transactions/simulate et renvoie la décision", async () => {
    vi.mocked(api.post).mockResolvedValue({ data: { tx_id: "TX-9", status: "BLOCKED", probability: 0.99, uncertainty_score: 0.2, is_uncertain: false, model_version: "v1" } });
    const payload = { scenario: "fraud" as const, amount: 318.11, currency: "EUR", country: "PL", merchant_category: "wire_transfer_foreign" };
    const res = await runSimulation(payload);
    expect(api.post).toHaveBeenCalledWith("/api/v1/transactions/simulate", payload);
    expect(res.decision).toBe("BLOCKED");
  });

  it("le flux récent accepte une liste simple (contrat) et ignore les transactions sans décision", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: [{ id: "TX-1", decision: "APPROVED", amount: 10 }, { id: "TX-2", status: "PENDING" }] });
    const list = await fetchRecentTransactions(8);
    expect(api.get).toHaveBeenCalledWith("/api/v1/transactions", { params: { limit: 8 } });
    expect(list.map((t) => t.id)).toEqual(["TX-1"]);
  });
});
