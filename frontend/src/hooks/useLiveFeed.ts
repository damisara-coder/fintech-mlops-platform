import { useEffect, useState } from "react";
import { fetchRecentTransactions } from "../api/dashboard";
import { fromTxDecided } from "../api/adapters";
import type { WsEvent } from "../api/contracts";
import { FEED_URL } from "../api/feed";
import type { Transaction } from "../types";

export type FeedStatus = "connecting" | "live" | "polling";

const MAX_ITEMS = 8; // lignes affichées dans le tableau
const MAX_HISTORY = 60; // transactions gardées pour les graphiques de la session
const POLL_MS = 5000; // intervalle du polling de secours
const RETRY_MS = 10000; // délai avant de retenter le WebSocket

/** Ajoute des transactions en tête, sans doublon d'identifiant. */
function merge(prev: Transaction[], incoming: Transaction[]): Transaction[] {
  const ids = new Set(incoming.map((t) => t.id));
  return [...incoming, ...prev.filter((t) => !ids.has(t.id))].slice(0, MAX_HISTORY);
}

/**
 * Live Feed des transactions.
 * 1) charge la liste récente une fois (GET /api/v1/transactions),
 * 2) ouvre le WebSocket /ws/tx : TX_DECIDED ajoute une ligne en haut, QUEUE_UPDATED met à jour la file de revue,
 * 3) si le WebSocket coupe (ou ne s'ouvre pas), passe en polling et retente la connexion.
 * Le WebSocket est public côté Gateway (pas de jeton). Debug : ?feed=polling force le polling.
 *
 * items   : les 8 dernières transactions (tableau)
 * history : jusqu'à 60 transactions de la session (graphiques)
 * pending : nombre de transactions en revue annoncé par QUEUE_UPDATED (undefined tant qu'aucun événement reçu)
 */
export function useLiveFeed() {
  const [history, setHistory] = useState<Transaction[]>([]);
  const [pending, setPending] = useState<number | undefined>(undefined);
  const [status, setStatus] = useState<FeedStatus>("connecting");

  useEffect(() => {
    let stopped = false;
    let socket: WebSocket | null = null;
    let pollTimer: ReturnType<typeof setInterval> | undefined;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;

    const poll = async () => {
      try {
        const list = await fetchRecentTransactions(MAX_ITEMS);
        if (!stopped) setHistory((prev) => merge(prev, list));
      } catch {
        // on garde la liste actuelle si la requête échoue
      }
    };

    const startPolling = () => {
      if (pollTimer || stopped) return;
      setStatus("polling");
      pollTimer = setInterval(poll, POLL_MS);
    };

    const stopPolling = () => {
      if (pollTimer) clearInterval(pollTimer);
      pollTimer = undefined;
    };

    const connect = () => {
      if (stopped) return;
      if (new URLSearchParams(window.location.search).get("feed") === "polling") {
        startPolling();
        return;
      }
      try {
        socket = new WebSocket(FEED_URL);
      } catch {
        startPolling();
        retryTimer = setTimeout(connect, RETRY_MS);
        return;
      }
      socket.onopen = () => {
        stopPolling();
        setStatus("live");
      };
      socket.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data as string) as WsEvent;
          if (msg.type === "TX_DECIDED") setHistory((prev) => merge(prev, [fromTxDecided(msg)]));
          else if (msg.type === "QUEUE_UPDATED") setPending(msg.pending);
          // POD_EVENT : réservé à System Health
        } catch {
          // message illisible : on l'ignore
        }
      };
      socket.onerror = () => socket?.close();
      socket.onclose = () => {
        if (stopped) return;
        startPolling();
        retryTimer = setTimeout(connect, RETRY_MS);
      };
    };

    poll(); // liste initiale
    connect();

    return () => {
      stopped = true;
      stopPolling();
      clearTimeout(retryTimer);
      socket?.close();
    };
  }, []);

  return { items: history.slice(0, MAX_ITEMS), history, pending, status };
}
