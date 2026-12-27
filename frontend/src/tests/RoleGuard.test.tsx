import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { toast } from "sonner";
import RoleGuard from "../auth/RoleGuard";

const auth = vi.hoisted(() => ({ role: "ANALYST" }));
vi.mock("../auth/useAuth", () => ({
  useAuth: () => ({ user: { name: "Test", email: "t@t.ma", role: auth.role } }),
}));
vi.mock("sonner", () => ({ toast: { error: vi.fn() } }));

function renderHealthRoute() {
  return render(
    <MemoryRouter initialEntries={["/health"]}>
      <Routes>
        <Route path="/health" element={<RoleGuard path="/health"><div>Contenu de la santé</div></RoleGuard>} />
        <Route path="/review" element={<div>Page review</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("RoleGuard", () => {
  beforeEach(() => vi.clearAllMocks());

  it("renvoie un analyste vers sa page d'accueil avec un message d'accès refusé", () => {
    auth.role = "ANALYST";
    renderHealthRoute();
    expect(screen.getByText("Page review")).toBeInTheDocument();
    expect(screen.queryByText("Contenu de la santé")).not.toBeInTheDocument();
    expect(toast.error).toHaveBeenCalledWith(expect.stringContaining("Accès refusé"), expect.anything());
  });

  it("laisse passer un ADMIN sur System Health", () => {
    auth.role = "ADMIN";
    renderHealthRoute();
    expect(screen.getByText("Contenu de la santé")).toBeInTheDocument();
    expect(toast.error).not.toHaveBeenCalled();
  });
});
