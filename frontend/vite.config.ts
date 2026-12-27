/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    // Test contre la vraie Gateway (VITE_USE_MOCKS=false, VITE_API_URL=/) : évite le blocage CORS,
    // car la Gateway n'autorise que les origines localhost:5173, :3000 et :80.
    proxy: {
      "/api": "http://localhost:8080",
      "/ws": { target: "ws://localhost:8080", ws: true },
    },
  },
  // Plotly (2D ~1,4 Mo, 3D ~1,7 Mo) est chargé à la demande, uniquement sur ML Analytics : on relève la limite d'avertissement en conséquence.
  build: { chunkSizeWarningLimit: 2000 },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/tests/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
