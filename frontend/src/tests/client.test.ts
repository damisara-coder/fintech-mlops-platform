import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";
import { api, setAuthHandlers, setTokens } from "../api/client";

/** Faux serveur : 401 tant que le jeton n'est pas « Bearer new », sinon réponse normale. */
function installFakeServer(opts: { alwaysReject?: { url: string; message: string } } = {}) {
  const adapter = async (config: InternalAxiosRequestConfig) => {
    const reject = (status: number, message: string) => {
      throw new AxiosError(message, "ERR_BAD_REQUEST", config, null, {
        status, statusText: "", headers: {}, config, data: { message },
      });
    };
    if (opts.alwaysReject && config.url === opts.alwaysReject.url) reject(401, opts.alwaysReject.message);
    if (String(config.headers.Authorization) !== "Bearer new") reject(401, "Jeton expiré");
    return { data: { ok: true }, status: 200, statusText: "OK", headers: {}, config };
  };
  api.defaults.adapter = adapter;
}

describe("client API : renouvellement du jeton", () => {
  const expired = vi.fn();
  const refreshed = vi.fn();

  beforeEach(() => {
    setTokens("old", "refresh-1");
    setAuthHandlers({ expired, refreshed });
  });
  afterEach(() => {
    setTokens(null, null);
    setAuthHandlers({ expired: null, refreshed: null });
    vi.restoreAllMocks();
    expired.mockClear();
    refreshed.mockClear();
  });

  it("sur un 401, renouvelle le jeton en silence puis rejoue la requête", async () => {
    installFakeServer();
    const post = vi.spyOn(axios, "post").mockResolvedValue({ data: { token: "new", refresh_token: "refresh-2" } });

    const res = await api.get("/api/v1/dashboard/kpis");

    expect(res.data).toEqual({ ok: true });
    expect(post).toHaveBeenCalledTimes(1);
    expect(post.mock.calls[0][1]).toEqual({ refresh_token: "refresh-1" });
    expect(refreshed).toHaveBeenCalled();
    expect(expired).not.toHaveBeenCalled();
  });

  it("si plusieurs requêtes échouent en même temps, un seul renouvellement est demandé", async () => {
    installFakeServer();
    const post = vi.spyOn(axios, "post").mockResolvedValue({ data: { token: "new" } });

    await Promise.all([api.get("/api/v1/a"), api.get("/api/v1/b"), api.get("/api/v1/c")]);

    expect(post).toHaveBeenCalledTimes(1);
  });

  it("si le renouvellement échoue, vide la session et prévient l'application", async () => {
    installFakeServer();
    vi.spyOn(axios, "post").mockRejectedValue(new Error("refresh refusé"));

    await expect(api.get("/api/v1/dashboard/kpis")).rejects.toThrow("Session expirée");
    expect(expired).toHaveBeenCalledTimes(1);
  });

  it("un 401 sur le login garde le message du serveur et ne tente aucun renouvellement", async () => {
    installFakeServer({ alwaysReject: { url: "/api/v1/auth/login", message: "Identifiants invalides" } });
    const post = vi.spyOn(axios, "post");

    await expect(api.post("/api/v1/auth/login", {})).rejects.toThrow("Identifiants invalides");
    expect(post).not.toHaveBeenCalled();
    expect(expired).not.toHaveBeenCalled();
  });
});
