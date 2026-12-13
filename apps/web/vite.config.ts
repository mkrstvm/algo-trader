/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The compose api listens on host port 8100 (infra/docker-compose.yml).
const apiProxy = { "/api": process.env.ALGO_TRADER_API_PROXY ?? "http://localhost:8100" };

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5174, proxy: apiProxy },
  preview: { proxy: apiProxy },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    unstubGlobals: true,
  },
});
