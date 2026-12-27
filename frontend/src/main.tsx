import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./index.css";

const RELOAD_FLAG = "msw-reloaded";

async function start() {
  if (import.meta.env.VITE_USE_MOCKS !== "false") {
    const { worker } = await import("./mocks/browser");
    await worker.start({ onUnhandledRequest: "bypass" });

    // Après un rechargement forcé (Ctrl+Maj+R) ou à la toute première visite, la page n'est pas
    // encore « contrôlée » par le faux backend : les appels partiraient alors vers le vrai réseau
    // (« Network Error »). On recharge une seule fois pour que le faux backend soit actif.
    if ("serviceWorker" in navigator) {
      if (navigator.serviceWorker.controller) {
        sessionStorage.removeItem(RELOAD_FLAG);
      } else if (!sessionStorage.getItem(RELOAD_FLAG)) {
        sessionStorage.setItem(RELOAD_FLAG, "1");
        window.location.reload();
        return;
      }
    }
  }
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </StrictMode>
  );
}

start();
