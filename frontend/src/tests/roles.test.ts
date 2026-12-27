import { describe, expect, it } from "vitest";
import { HOME, canAccess } from "../auth/roles";

describe("rôles", () => {
  it("redirige chaque rôle vers sa page d'accueil (cahier des charges)", () => {
    expect(HOME).toEqual({
      ANALYST: "/review",
      RISK_OPS: "/dashboard",
      DEV: "/analytics",
      ADMIN: "/health",
    });
  });

  it("chaque rôle peut ouvrir sa page d'accueil ; l'analyste voit le Dashboard (flux en direct) mais pas System Health ni ML Analytics", () => {
    for (const [role, path] of Object.entries(HOME)) {
      expect(canAccess(role as keyof typeof HOME, path)).toBe(true);
    }
    expect(canAccess("ANALYST", "/dashboard")).toBe(true);
    expect(canAccess("ANALYST", "/health")).toBe(false);
    expect(canAccess("ANALYST", "/analytics")).toBe(false);
    expect(canAccess("DEV", "/dashboard")).toBe(false);
    expect(canAccess("ADMIN", "/dashboard")).toBe(true);
  });
});
