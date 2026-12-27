import type { UserRole } from "../types";

/** Page d'accueil de chaque rôle (redirections annoncées dans le cahier des charges). */
export const HOME: Record<UserRole, string> = {
  ANALYST: "/review",
  RISK_OPS: "/dashboard",
  DEV: "/analytics",
  ADMIN: "/health",
};

/**
 * Qui peut ouvrir quelle page.
 * Matrice validée par P1 (26/12/2026), avec l'ajout recommandé de l'ANALYST sur le Dashboard.
 * Pour changer un droit, il suffit de modifier cette liste.
 */
export const ACCESS: Record<string, UserRole[]> = {
  "/dashboard": ["ANALYST", "RISK_OPS", "ADMIN"], // lecture du flux avant de traiter la file (recommandé par P1)
  "/review": ["ANALYST", "RISK_OPS", "ADMIN"],
  "/simulator": ["ANALYST", "RISK_OPS", "DEV", "ADMIN"],
  "/analytics": ["DEV", "RISK_OPS", "ADMIN"],
  "/health": ["DEV", "ADMIN"],
};

export function canAccess(role: UserRole, path: string): boolean {
  const allowed = ACCESS[path];
  return allowed ? allowed.includes(role) : true;
}
