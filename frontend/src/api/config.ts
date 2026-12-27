/**
 * URL de base de l'API.
 * - par défaut : http://localhost:8080 (Gateway en local)
 * - "/" ou "" : même domaine que la page (derrière l'Ingress Kubernetes) ; les appels partent alors de /api/v1/...
 * Les slashs de fin sont retirés pour éviter les adresses « //api/... ».
 */
export const API_URL: string = (import.meta.env.VITE_API_URL ?? "http://localhost:8080").replace(/\/+$/, "");
