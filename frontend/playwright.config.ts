import { defineConfig } from "@playwright/test";

// CHROMIUM_PATH points at a system Chromium (the sandbox has one); CI installs Playwright's own.
const executablePath = process.env.CHROMIUM_PATH || undefined;

export default defineConfig({
  testDir: "tests",
  fullyParallel: true,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:4173",
    launchOptions: { executablePath, args: ["--no-sandbox"] },
  },
  webServer: {
    command: "npm run build && npm run preview",
    url: "http://127.0.0.1:4173",
    stdout: "pipe", // shown when the server does not come up
    stderr: "pipe",
    reuseExistingServer: false, // always test the build made just now, never an old preview
    timeout: 120_000,
  },
});
