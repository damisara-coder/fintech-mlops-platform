import { API_URL } from "./config";

/** Chemin du WebSocket du Live Feed (contrat : /ws/tx). */
const WS_PATH = "/ws/tx";

/** Construit une adresse ws:// ou wss:// sur le même domaine que la page. */
function sameOrigin(path: string): string {
  const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${window.location.host}${path}`;
}

/**
 * URL du WebSocket du Live Feed. VITE_WS_URL peut valoir :
 * - un chemin commençant par "/" (ex. /ws/tx) : adresse construite sur le domaine de la page (Ingress Kubernetes) ;
 * - une URL complète (ex. ws://localhost:8080/ws/tx).
 * Sans VITE_WS_URL, l'adresse est déduite de VITE_API_URL.
 */
function buildFeedUrl(): string {
  const configured = import.meta.env.VITE_WS_URL;
  if (configured?.startsWith("/")) return sameOrigin(configured);
  if (configured) return configured;
  return API_URL ? API_URL.replace(/^http/, "ws") + WS_PATH : sameOrigin(WS_PATH);
}

export const FEED_URL: string = buildFeedUrl();
