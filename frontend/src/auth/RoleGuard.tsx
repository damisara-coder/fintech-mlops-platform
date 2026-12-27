import { useEffect, type ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { toast } from "sonner";
import { useAuth } from "./useAuth";
import { HOME, canAccess } from "./roles";

/** Laisse passer seulement les rôles autorisés ; sinon renvoie vers la page d'accueil du rôle avec un message. */
export default function RoleGuard({ path, children }: { path: string; children: ReactNode }) {
  const { user } = useAuth();
  const allowed = !!user && canAccess(user.role, path);

  useEffect(() => {
    if (user && !allowed) {
      toast.error("Accès refusé : votre rôle ne permet pas d'ouvrir cette page.", { id: "forbidden" });
    }
  }, [user, allowed]);

  if (!user) return null; // la route Protected s'occupe de renvoyer vers le login
  return allowed ? <>{children}</> : <Navigate to={HOME[user.role]} replace />;
}
