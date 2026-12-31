import { defineConfig } from "@playwright/test";

/**
 * End-to-end tests run a real backend (temporary database and storage, see e2e/start-backend.mjs)
 * and a production build of the frontend on separate ports, so a developer's own servers on
 * 3000/8000 are not affected.
 *
 * Browser: the installed Microsoft Edge (`channel: "msedge"`), so no browser download is needed.
 * Set E2E_BROWSER_CHANNEL=chrome to use Google Chrome, or "" for Playwright's bundled Chromium
 * (requires `npx playwright install chromium`).
 */
const WEB_PORT = 3100;
const API_PORT = 8100;
const WEB_ORIGIN = `http://localhost:${WEB_PORT}`;
const API_ORIGIN = `http://localhost:${API_PORT}`;
const channel = process.env.E2E_BROWSER_CHANNEL ?? "msedge";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"]],
  use: {
    baseURL: WEB_ORIGIN,
    channel: channel || undefined,
    headless: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  outputDir: "./test-results",
  webServer: [
    {
      command: "node e2e/start-backend.mjs",
      url: `${API_ORIGIN}/api/v1/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { E2E_API_PORT: String(API_PORT), E2E_WEB_ORIGIN: WEB_ORIGIN },
    },
    {
      // Separate build directory so the regular `.next` output is left alone.
      command: `npx next build && npx next start --port ${WEB_PORT}`,
      url: WEB_ORIGIN,
      reuseExistingServer: false,
      timeout: 300_000,
      env: { NEXT_PUBLIC_API_BASE_URL: API_ORIGIN, AUTOINSPECT_NEXT_DIST_DIR: ".next-e2e" },
    },
  ],
});
