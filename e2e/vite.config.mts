/**
 * Vite config of the e2e web server: the frontend's own config, built once per run and served by
 * `vite preview` (playwright.config.ts), with the frontend's proxy to the e2e backend.
 *
 * Why a build and not the dev server: the dev server serves every module on its own, and opening a
 * project in it takes ~800 requests (the app's ~390 modules, Monaco's ~180 pre-bundled chunks plus
 * ~170 raw files and stylesheets). Chrome sends at most 6 HTTP/1.1 requests per host at a time, so
 * the editor appeared 10–25 s after the page load (more with two workers on a busy machine) and
 * specs timed out on "Connecting …" while backend and database were idle (docs/develop/testing.md).
 * The build is also what users run.
 *
 * Used as `vite build|preview --config ../e2e/vite.config.mts` with cwd = frontend/. The output goes
 * to `E2E_WEB_DIST`, one directory per web port, and so does the cache directory: Vite refuses a
 * second build or preview with the same cache directory (its command lock), so suites with
 * E2E_PORT_OFFSET running at the same time would otherwise fail to start.
 */
import path from "node:path";
import { fileURLToPath } from "node:url";
import frontendConfig from "../frontend/vite.config.ts";

type Env = { command: "build" | "serve"; mode: string; isSsrBuild?: boolean; isPreview?: boolean };
type AnyConfig = Record<string, any>;

const OUT_DIR = process.env.E2E_WEB_DIST || fileURLToPath(new URL("./dist/web", import.meta.url));

export default async (env: Env) => {
    const base: AnyConfig =
        typeof frontendConfig === "function" ? await (frontendConfig as (e: Env) => AnyConfig)(env) : frontendConfig;
    return {
        ...base,
        root: process.cwd(),
        clearScreen: false,
        cacheDir: `node_modules/.vite-e2e/${path.basename(OUT_DIR)}`,
        build: { ...(base.build ?? {}), outDir: OUT_DIR, emptyOutDir: true },
        // The same /api, /mcp and /git proxy as the dev server (websockets included).
        preview: { ...(base.preview ?? {}), proxy: base.server?.proxy },
    };
};
