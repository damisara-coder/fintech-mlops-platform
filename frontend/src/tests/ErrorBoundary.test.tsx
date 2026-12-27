import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import ErrorBoundary from "../components/ErrorBoundary";

function Boom(): never {
  throw new Error("Écran cassé");
}

describe("ErrorBoundary", () => {
  beforeEach(() => vi.spyOn(console, "error").mockImplementation(() => {})); // évite le bruit dans le terminal
  afterEach(() => vi.restoreAllMocks());

  it("affiche un message d'erreur au lieu d'une page blanche", () => {
    render(<ErrorBoundary><Boom /></ErrorBoundary>);
    expect(screen.getByRole("alert")).toHaveTextContent("Une erreur est survenue");
    expect(screen.getByText("Écran cassé")).toBeInTheDocument();
  });

  it("se remet à zéro quand la page change (resetKey)", () => {
    const { rerender } = render(<ErrorBoundary resetKey="/health"><Boom /></ErrorBoundary>);
    expect(screen.getByRole("alert")).toBeInTheDocument();

    rerender(<ErrorBoundary resetKey="/review"><div>Page normale</div></ErrorBoundary>);
    expect(screen.getByText("Page normale")).toBeInTheDocument();
  });
});
