import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useLiveFeed } from "../hooks/useLiveFeed";

vi.mock("../api/dashboard", () => ({ fetchRecentTransactions: vi.fn().mockResolvedValue([]) }));

/** Faux WebSocket : le test déclenche lui-même onopen / onmessage / onclose. */
class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: (() => void) | null = null;
  url: string;
  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }
  close() {}
}

// Événements du contrat websocket-events.json
const send = (ws: FakeWebSocket, id: string) =>
  ws.onmessage?.({
    data: JSON.stringify({ type: "TX_DECIDED", tx_id: id, client_name: "L. Benali", amount: "550.00 €", decision: "APPROVED", risk_score: 5, probability: 0.05, uncertainty_score: 0.1 }),
  });
const sendQueue = (ws: FakeWebSocket, pending: number) => ws.onmessage?.({ data: JSON.stringify({ type: "QUEUE_UPDATED", pending, delta: 1 }) });

describe("useLiveFeed", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    FakeWebSocket.instances = [];
    vi.stubGlobal("WebSocket", FakeWebSocket);
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    window.history.pushState({}, "", "/");
  });

  it("passe en LIVE à l'ouverture, met les nouvelles transactions en haut, sans doublon, 8 au maximum", async () => {
    const { result } = renderHook(() => useLiveFeed());
    await act(async () => {});
    const ws = FakeWebSocket.instances[0];

    act(() => ws.onopen?.());
    expect(result.current.status).toBe("live");

    act(() => {
      for (let i = 1; i <= 10; i++) send(ws, `TX-${i}`);
      send(ws, "TX-10"); // même id : pas de doublon
    });
    expect(result.current.items).toHaveLength(8);
    expect(result.current.items[0].id).toBe("TX-10");
    expect(result.current.items.filter((t) => t.id === "TX-10")).toHaveLength(1);
  });

  it("met à jour la file de revue avec QUEUE_UPDATED et ignore les messages inconnus", async () => {
    const { result } = renderHook(() => useLiveFeed());
    await act(async () => {});
    const ws = FakeWebSocket.instances[0];
    act(() => ws.onopen?.());
    expect(result.current.pending).toBeUndefined();

    act(() => {
      sendQueue(ws, 318);
      ws.onmessage?.({ data: "pas du json" });
      ws.onmessage?.({ data: JSON.stringify({ type: "POD_EVENT", pod: "risk-service-1", state: "Terminating" }) });
    });
    expect(result.current.pending).toBe(318);
    expect(result.current.items).toHaveLength(0);
  });

  it("bascule en POLLING quand le WebSocket se coupe", async () => {
    const { result } = renderHook(() => useLiveFeed());
    await act(async () => {});
    const ws = FakeWebSocket.instances[0];
    act(() => ws.onopen?.());

    act(() => ws.onclose?.());
    expect(result.current.status).toBe("polling");
  });

  it("avec ?feed=polling, n'ouvre aucun WebSocket", async () => {
    window.history.pushState({}, "", "/dashboard?feed=polling");
    const { result } = renderHook(() => useLiveFeed());
    await act(async () => {});

    expect(FakeWebSocket.instances).toHaveLength(0);
    expect(result.current.status).toBe("polling");
  });
});
