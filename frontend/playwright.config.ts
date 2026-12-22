import { defineConfig } from "@playwright/test";

// CHROMIUM_PATH points at a system Chromium (the sandbox has one); CI installs Playwright's own.
const executablePath = process.env.CHROMIUM_PATH || undefined;
// E2E_PORT lets two checkouts test at once
const port = Number(process.env.E2E_PORT) || 4173;
const url = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: "tests",
  fullyParallel: true,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: url,
    launchOptions: { executablePath, args: ["--no-sandbox"] },
  },
  webServer: {
    command: `npm run build && npx vite preview --host 127.0.0.1 --port ${port} --strictPort`,
    url,
    stderr: "pipe", // shown when the server does not come up
    reuseExistingServer: false, // always test the build made just now, never an old preview
    timeout: 120_000,
  },
});
