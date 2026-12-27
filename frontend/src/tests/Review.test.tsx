import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { toast } from "sonner";
import Review from "../screens/Review";
import { fetchReviewQueue, submitReview } from "../api/review";
import { makeTx } from "./fixtures";

vi.mock("../api/review", () => ({ fetchReviewQueue: vi.fn(), submitReview: vi.fn() }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

describe("Human Review : mise à jour optimiste", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(fetchReviewQueue).mockResolvedValue([
      makeTx("TX-001", { uncertainty: 0.4 }),
      makeTx("TX-002", { uncertainty: 0.2 }),
    ]);
  });

  it("retire la ligne tout de suite, puis la remet dans la file si le serveur répond une erreur", async () => {
    let rejectSubmit!: (e: Error) => void;
    vi.mocked(submitReview).mockImplementation(() => new Promise((_, reject) => { rejectSubmit = reject; }));

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><Review /></QueryClientProvider>);

    // La transaction la plus incertaine (TX-001) est sélectionnée en premier.
    await waitFor(() => expect(screen.getAllByText("TX-001").length).toBeGreaterThan(0));

    fireEvent.click(screen.getByRole("button", { name: /Approve/ }));

    // 1) retrait immédiat, avant la réponse du serveur
    await waitFor(() => expect(screen.queryAllByText("TX-001")).toHaveLength(0));
    expect(screen.getAllByText("TX-002").length).toBeGreaterThan(0);
    expect(submitReview).toHaveBeenCalledWith("TX-001", "APPROVE", "");

    // 2) le serveur échoue : la ligne revient et un message d'erreur s'affiche
    await act(async () => rejectSubmit(new Error("Erreur serveur simulée")));
    await waitFor(() => expect(screen.getAllByText("TX-001").length).toBeGreaterThan(0));
    expect(toast.error).toHaveBeenCalledWith(expect.stringContaining("Erreur serveur simulée"));
  });

  it("refuse d'escalader sans commentaire et n'appelle pas le serveur", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><Review /></QueryClientProvider>);
    await waitFor(() => expect(screen.getAllByText("TX-001").length).toBeGreaterThan(0));

    fireEvent.click(screen.getByRole("button", { name: /Escalate/ }));

    expect(toast.error).toHaveBeenCalledWith(expect.stringContaining("commentaire est obligatoire"));
    expect(submitReview).not.toHaveBeenCalled();
    expect(screen.getAllByText("TX-001").length).toBeGreaterThan(0);
  });
});
