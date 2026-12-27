import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

// Nettoie l'écran de test entre deux tests.
afterEach(() => cleanup());
