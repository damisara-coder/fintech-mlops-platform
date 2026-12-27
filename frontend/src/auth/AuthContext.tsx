import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import type { User } from "../types";
import { isMockMode, setAuthHandlers, setTokens } from "../api/client";
import { loginRequest } from "../api/auth";
import { AuthContext } from "./useAuth";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const queryClient = useQueryClient();

  const login = useCallback(async (email: string, password: string) => {
    const res = await loginRequest(email, password);
    setTokens(res.token, res.refresh_token ?? null); // jetons gardés en mémoire uniquement
    const u: User = { name: res.name, email: res.email, role: res.role, organization: res.organization };
    setUser(u);
    return u;
  }, []);

  const logout = useCallback(() => {
    setTokens(null, null);
    setUser(null);
    queryClient.clear(); // ne jamais montrer les données d'un utilisateur au suivant
  }, [queryClient]);

  // Session perdue (renouvellement impossible) : retour au login avec un message.
  useEffect(() => {
    setAuthHandlers({
      expired: () => {
        logout();
        toast.error("Session expirée. Veuillez vous reconnecter.", { id: "session-expired" });
      },
      refreshed: isMockMode() ? () => toast.message("Jeton renouvelé en silence (mode simulé)", { id: "token-refreshed" }) : null,
    });
    return () => setAuthHandlers({ expired: null, refreshed: null });
  }, [logout]);

  const value = useMemo(() => ({ user, login, logout }), [user, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
