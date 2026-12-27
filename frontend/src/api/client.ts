import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";

import { API_URL } from "./config";

export const api = axios.create({ baseURL: API_URL, timeout: 12000 });

// Les deux jetons restent en mémoire uniquement (jamais dans le stockage du navigateur ni dans une URL).
// TODO P1 : valider la stratégie de refresh token (corps exact de POST /api/v1/auth/refresh).
let accessToken: string | null = null;
let refreshToken: string | null = null;
export const setAccessToken = (token: string | null) => { accessToken = token; };
export const setTokens = (access: string | null, refresh: string | null) => {
  accessToken = access;
  refreshToken = refresh;
};

// L'application s'abonne pour être prévenue quand la session est perdue / le jeton renouvelé.
let onSessionExpired: (() => void) | null = null;
let onTokenRefreshed: (() => void) | null = null;
export const setAuthHandlers = (handlers: { expired: (() => void) | null; refreshed: (() => void) | null }) => {
  onSessionExpired = handlers.expired;
  onTokenRefreshed = handlers.refreshed;
};

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  return config;
});

// Une seule demande de renouvellement à la fois, partagée par toutes les requêtes qui échouent en même temps.
let refreshing: Promise<string> | null = null;

async function refreshAccessToken(): Promise<string> {
  if (!refreshToken) throw new Error("Pas de refresh token");
  // axios « nu » (sans intercepteurs) pour éviter toute boucle
  const { data } = await axios.post<{ token: string; refresh_token?: string }>(
    `${API_URL}/api/v1/auth/refresh`,
    { refresh_token: refreshToken },
    { timeout: 12000 },
  );
  accessToken = data.token;
  if (data.refresh_token) refreshToken = data.refresh_token;
  return data.token;
}

type RetriableConfig = InternalAxiosRequestConfig & { _retry?: boolean };

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<{ message?: string }>) => {
    const original = error.config as RetriableConfig | undefined;
    const isAuthCall = original?.url?.includes("/api/v1/auth/");

    // Jeton expiré : on tente un renouvellement silencieux, puis on rejoue la requête une seule fois.
    if (error.response?.status === 401 && original && !original._retry && !isAuthCall && accessToken) {
      original._retry = true;
      try {
        refreshing ??= refreshAccessToken().finally(() => { refreshing = null; });
        const token = await refreshing;
        onTokenRefreshed?.();
        original.headers.Authorization = `Bearer ${token}`;
        return await api(original);
      } catch {
        // Échec du renouvellement : on vide la session (l'application revient alors au login).
        setTokens(null, null);
        onSessionExpired?.();
        return Promise.reject(new Error("Session expirée. Veuillez vous reconnecter."));
      }
    }

    const message = error.response?.data?.message || error.message || "Erreur réseau";
    return Promise.reject(new Error(message));
  },
);

export const isMockMode = () => import.meta.env.VITE_USE_MOCKS !== "false";
