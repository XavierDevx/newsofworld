import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The API has no /api prefix; in development the dev server proxies /api to the backend and
// strips it, so page routes (/story/12) never collide with API routes (/stories/12).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: process.env.NOW_API_TARGET ?? "http://127.0.0.1:8000",
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  test: { include: ["src/**/*.test.ts"] },
});
