import { useQuery } from "@tanstack/react-query";
import { fetchHealth } from "../api/health";

/**
 * État de santé du système, rafraîchi toutes les 10 s
 * (partagé par la bannière, la barre latérale et la page).
 * `enabled` = false pour les rôles qui n'ont pas le droit de voir cette information.
 */
export function useSystemHealth(enabled = true) {
  return useQuery({
    queryKey: ["system-health"],
    queryFn: fetchHealth,
    refetchInterval: 10000,
    retry: 0,
    enabled,
  });
}
