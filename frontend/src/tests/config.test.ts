import { afterEach, describe, expect, it, vi } from "vitest";

/** Recharge les modules avec les variables VITE_* voulues. */
async function load(env: Record<string, string>) {
  vi.resetModules();
  for (const [k, v] of Object.entries(env)) vi.stubEnv(k, v);
  const config = await import("../api/config");
  const feed = await import("../api/feed");
  return { API_URL: config.API_URL, FEED_URL: feed.FEED_URL };
}

describe("adresses de l'API et du WebSocket", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("en local, utilise la Gateway et le chemin /ws/tx du contrat", async () => {
    const { API_URL, FEED_URL } = await load({ VITE_API_URL: "http://localhost:8080", VITE_WS_URL: "" });
    expect(API_URL).toBe("http://localhost:8080");
    expect(FEED_URL).toBe("ws://localhost:8080/ws/tx");
  });

  it("derrière l'Ingress, VITE_API_URL=\"/\" donne un chemin relatif sans double slash", async () => {
    const { API_URL } = await load({ VITE_API_URL: "/" });
    expect(API_URL).toBe("");
  });

  it("un VITE_WS_URL en chemin (/ws/tx) est transformé en ws:// sur le domaine de la page", async () => {
    const { FEED_URL } = await load({ VITE_API_URL: "/", VITE_WS_URL: "/ws/tx" });
    expect(FEED_URL).toBe(`ws://${window.location.host}/ws/tx`);
  });
});
