import { existsSync, readdirSync } from "node:fs";
import { join } from "node:path";

import { defineConfig, devices } from "@playwright/test";

/**
 * chrome-headless-shell in a custom PLAYWRIGHT_BROWSERS_PATH can fail to locate
 * icudtl.dat ("not found in bundle") and then crash the GPU process. Prefer the
 * full Chrome for Testing binary from the same install when it is present.
 */
function chromeForTestingExecutable(): string | undefined {
  const root = process.env.PLAYWRIGHT_BROWSERS_PATH;
  if (!root) return undefined;
  try {
    const dir = readdirSync(root).find((name) => /^chromium-\d+$/.test(name));
    if (!dir) return undefined;
    const exe = join(
      root,
      dir,
      "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
    );
    return existsSync(exe) ? exe : undefined;
  } catch {
    return undefined;
  }
}

const chromeForTesting = chromeForTestingExecutable();

/**
 * Default: build once (`npm run build`), then Playwright starts the production standalone server
 * on :3100 and waits for /healthz before running tests. The API must already be running and
 * seeded with the DEMO fixture (checked in global-setup.ts).
 *
 * Set E2E_BASE_URL to test an already running server instead (e.g. the dev server on :3000);
 * no server is started in that case.
 */
const externalBaseUrl = process.env.E2E_BASE_URL;
const PORT = 3100;
const baseURL = externalBaseUrl ?? `http://127.0.0.1:${PORT}`;
const isCI = !!process.env.CI;

export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/global-setup.ts",
  fullyParallel: true,
  forbidOnly: isCI,
  // No automatic retries: a flaky test must be fixed, not hidden.
  retries: 0,
  // Each worker renders WebGL maps in software. More than one overloads an 8 GB machine, and
  // tests then fail on time limits. Use `--workers` on a larger one.
  workers: isCI ? 2 : 1,
  timeout: 30_000,
  expect: { timeout: 5_000 },
  reporter: isCI
    ? [["list"], ["html", { open: "never" }], ["junit", { outputFile: "test-results/junit.xml" }]]
    : [["list"], ["html", { open: "never" }]],
  use: {
    baseURL,
    navigationTimeout: 15_000,
    actionTimeout: 10_000,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    launchOptions: chromeForTesting
      ? { executablePath: chromeForTesting, args: ["--headless=new"] }
      : undefined,
  },
  webServer: externalBaseUrl
    ? undefined
    : {
        command: "node scripts/start-standalone.mjs",
        url: `${baseURL}/healthz`,
        timeout: 60_000,
        reuseExistingServer: false,
        stdout: "pipe",
        stderr: "pipe",
        env: {
          PORT: String(PORT),
          HOSTNAME: "127.0.0.1",
          API_INTERNAL_URL: process.env.E2E_API_URL ?? "http://127.0.0.1:8000",
          INTERNAL_ACCESS_TOKEN: process.env.INTERNAL_ACCESS_TOKEN ?? "",
          NEXT_TELEMETRY_DISABLED: "1",
        },
      },
  projects: [
    { name: "desktop-chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile-chromium", use: { ...devices["Pixel 7"] } },
  ],
});
