import path from "node:path";
import { defineConfig, devices } from "@playwright/test";
import { PORTS } from "./ports";

/**
 * End-to-end suite for SQA Paper Tool.
 *
 *   docker compose -f infra/docker-compose.dev.yaml up -d   # Postgres + GROBID + LaTeX compiler
 *   cd e2e && npm install && npx playwright install chromium && npx playwright test
 *
 * Starts its own servers (never reuses running ones):
 *   - backend + worker :8081  mock LLM, fresh database e2e_8081, fresh data dir (git repos too),
 *                             compiler of the dev compose (:8060)
 *   - web              :5201  the frontend built once per run (`vite build`, ~40 s, in parallel with
 *                             the backend's start) and served by `vite preview`, proxy → :8081.
 *                             Not the dev server: its ~800 module requests per project open made the
 *                             editor appear only after 10–25 s (see vite.config.mts).
 * E2E_PORT_OFFSET=<n> shifts both ports (and so the database name).
 * Two projects: `chromium` (desktop, 1440 × 900) and `phone` (390 × 844, touch, `isMobile`), which runs
 * only the `mobile-*.spec.ts` specs of the mobile shell (ADR 7): `npx playwright test --project=phone`.
 */
const E2E_DIR = __dirname;
const FRONTEND_DIR = path.resolve(__dirname, "../frontend");
const WEB_CONFIG = path.join(E2E_DIR, "vite.config.mts");
const WEB_DIST = path.join(E2E_DIR, "dist", `web-${PORTS.web}`);
/** The phone's specs (390 × 844, touch): file names starting with `mobile-`. */
const MOBILE_SPECS = /(^|[\\/])mobile-[^\\/]*\.spec\.ts$/;

export default defineConfig({
    testDir: "./tests",
    outputDir: "./test-results",
    fullyParallel: false,
    forbidOnly: !!process.env.CI,
    retries: 0,
    // One shared backend and database; specs create their own data with unique names.
    workers: process.env.E2E_WORKERS ? Number(process.env.E2E_WORKERS) : 2,
    timeout: 60_000,
    expect: { timeout: 10_000 },
    reporter: [["list"], ["html", { open: "never", outputFolder: "./playwright-report" }]],
    use: {
        baseURL: `http://127.0.0.1:${PORTS.web}`,
        locale: "en-US",
        colorScheme: "light",
        viewport: { width: 1440, height: 900 },
        trace: "retain-on-failure",
        screenshot: "only-on-failure",
        actionTimeout: 10_000,
        // The production build registers a Workbox service worker; it would precache every chunk
        // in each fresh context. The suite tests the app, not the offline cache.
        serviceWorkers: "block",
    },
    // The phone (ADR 7, the mobile shell) runs only the `mobile-*` specs, the desktop everything else.
    projects: [
        { name: "chromium", testIgnore: MOBILE_SPECS, use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
        {
            name: "phone",
            testMatch: MOBILE_SPECS,
            use: { ...devices["Desktop Chrome"], viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true },
        },
    ],
    webServer: [
        {
            command: `bash ${path.join(E2E_DIR, "start-backend.sh")} ${PORTS.api}`,
            url: `http://127.0.0.1:${PORTS.api}/api/health`,
            env: { E2E_WEB_PORT: String(PORTS.web) },
            reuseExistingServer: false,
            timeout: 180_000,
            stdout: "ignore",
            stderr: "pipe",
        },
        {
            command: `npx vite build --config ${WEB_CONFIG} --logLevel warn`
                + ` && npx vite preview --config ${WEB_CONFIG} --port ${PORTS.web} --strictPort --host 127.0.0.1`,
            cwd: FRONTEND_DIR,
            url: `http://127.0.0.1:${PORTS.web}/`,
            env: { SQA_API_TARGET: `http://127.0.0.1:${PORTS.api}`, E2E_WEB_DIST: WEB_DIST },
            reuseExistingServer: false,
            timeout: 240_000, // the build, on a busy machine
            stdout: "ignore",
            stderr: "pipe",
        },
    ],
});
