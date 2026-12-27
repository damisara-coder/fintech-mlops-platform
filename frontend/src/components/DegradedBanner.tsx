import { AlertTriangle } from "lucide-react";
import { useAuth } from "../auth/useAuth";
import { canAccess } from "../auth/roles";
import { useSystemHealth } from "../hooks/useSystemHealth";
import "../health.css";

/** Bannière affichée sur tous les écrans quand le backend est injoignable ou dégradé. */
export default function DegradedBanner() {
  const { user } = useAuth();
  const canSee = !!user && canAccess(user.role, "/health");
  const { data, isError, refetch, isFetching } = useSystemHealth(canSee);
  if (!canSee) return null;

  if (isError) {
    return (
      <div className="degraded-banner" role="alert">
        <AlertTriangle size={16} />
        <span>
          <b>Backend injoignable</b> — Impossible de joindre l'API. Les données affichées peuvent être obsolètes.{" "}
          <button className="text-link" onClick={() => refetch()} disabled={isFetching}>
            {isFetching ? "Nouvelle tentative…" : "Réessayer"}
          </button>
        </span>
      </div>
    );
  }
  if (data && data.status !== "UP") {
    return (
      <div className="degraded-banner warn" role="status">
        <AlertTriangle size={16} />
        <span>
          <b>{data.status === "DOWN" ? "Service indisponible" : "Service dégradé"}</b>
          {" — "}{data.degraded_reason ?? "Certains services ne répondent pas normalement."}
        </span>
      </div>
    );
  }
  return null;
}
