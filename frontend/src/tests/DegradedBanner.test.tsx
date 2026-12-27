import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import DegradedBanner from "../components/DegradedBanner";

const state = vi.hoisted(() => ({
  role: "ADMIN",
  health: { data: undefined as unknown, isError: false, isFetching: false, refetch: vi.fn() },
}));
vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ user: { role: state.role } }) }));
vi.mock("../hooks/useSystemHealth", () => ({ useSystemHealth: () => state.health }));

describe("DegradedBanner", () => {
  beforeEach(() => {
    state.role = "ADMIN";
    state.health = { data: undefined, isError: false, isFetching: false, refetch: vi.fn() };
  });

  it("affiche « Backend injoignable » avec un bouton Réessayer qui relance la requête", () => {
    state.health.isError = true;
    render(<DegradedBanner />);
    expect(screen.getByText("Backend injoignable")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(state.health.refetch).toHaveBeenCalledTimes(1);
  });

  it("affiche « Service dégradé » avec la raison fournie par le backend", () => {
    state.health.data = { status: "DEGRADED", degraded_reason: "ML Serving lent", services: [] };
    render(<DegradedBanner />);
    expect(screen.getByText("Service dégradé")).toBeInTheDocument();
    expect(screen.getByText(/ML Serving lent/)).toBeInTheDocument();
  });

  it("n'affiche rien à un rôle qui n'a pas accès à l'état du système, même en cas de panne", () => {
    state.role = "ANALYST";
    state.health.isError = true;
    const { container } = render(<DegradedBanner />);
    expect(container).toBeEmptyDOMElement();
  });
});
