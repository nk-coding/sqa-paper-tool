import { fileURLToPath, URL } from "node:url";
import { loadEnv, type Connect, type Plugin } from "vite";
import { defineConfig } from "vitest/config";
import vue from "@vitejs/plugin-vue";
import tailwindcss from "@tailwindcss/vite";
import { VitePWA, type VitePWAOptions } from "vite-plugin-pwa";
import { bundledPackages, licenseList } from "./build/licenses.ts";
import { APP_FRAME_POLICY, OWN_POLICY_PREFIXES } from "./src/lib/security/framePolicy.ts";

/**
 * The dev server and `vite preview` (the e2e suite's web server) send the app's frame policy like nginx
 * does (src/lib/security/framePolicy.ts).
 */
function appFramePolicy(): Plugin {
    const policy: Connect.NextHandleFunction = (req, res, next) => {
        if (!OWN_POLICY_PREFIXES.some((p) => req.url?.startsWith(p))) res.setHeader("Content-Security-Policy", APP_FRAME_POLICY);
        next();
    };
    return {
        name: "app-frame-policy",
        configureServer: (server) => void server.middlewares.use(policy),
        configurePreviewServer: (server) => void server.middlewares.use(policy),
    };
}

/**
 * Service worker (vite-plugin-pwa `injectManifest`, source src/sw/sw.ts): page loads ask the server
 * first, so a deploy is loaded at once without a reload notice; every hashed chunk (Monaco, pdf.js,
 * KaTeX fonts, workers) is precached, so a repeat visit starts from the cache and the shell works
 * offline. Backend paths are never answered by the worker. Registration: src/pwa/;
 * docs/develop/deployment.md.
 */
const pwaOptions: Partial<VitePWAOptions> = {
    strategies: "injectManifest",
    srcDir: "src/sw",
    filename: "sw.ts",
    registerType: "autoUpdate",
    injectRegister: false,
    manifest: false, // public/site.webmanifest, linked from index.html
    injectManifest: {
        globPatterns: ["**/*.{js,mjs,css,html,woff2,ttf,svg,png,ico,webmanifest}"],
        // KaTeX also ships .woff/.ttf fallbacks every current browser skips (woff2 is enough).
        // HyLiMo (diagram editor ~2.5 MB, its language server worker ~4.8 MB) loads with the first
        // `.hyl` opened, a grammar of `assets/grammars/` (Shiki's, 2 MB in all) with the first file of its
        // language; precaching it would cost every visitor that download (docs/develop/hylimo.md).
        // drawio/: the self-hosted draw.io web app (public/drawio, docs/develop/drawio.md), ~70 MB.
        globIgnores: ["**/KaTeX_*.{woff,ttf}", "**/HylimoEditor-*.{js,css}", "**/server.worker-*.js", "drawio/**", "**/grammars/**"],
        maximumFileSizeToCacheInBytes: 10 * 1024 ** 2, // Monaco's chunk is several MB
    },
};

// Dev server on 5173; /api and /mcp go to the backend (`sqa-papers serve`, 127.0.0.1:8050).
export default defineConfig(({ mode }) => {
    const env = loadEnv(mode, process.cwd(), "");
    const apiTarget = process.env.SQA_API_TARGET || env.SQA_API_TARGET || "http://127.0.0.1:8050";
    const packages = new Set<string>(); // what the app and its workers bundle (build/licenses.ts)
    const root = fileURLToPath(new URL(".", import.meta.url));
    // Bundled by the service worker's own build, which no plugin of ours sees.
    const serviceWorker = ["workbox-core", "workbox-precaching", "workbox-routing", "workbox-window"];
    const proxy = { target: apiTarget, changeOrigin: true, secure: false };

    return {
        // Relative asset URLs: the same build serves at / or under any path prefix; index.html's
        // <base href> (set by the image's nginx from BASE_PATH) anchors them (src/lib/basePath.ts).
        base: "./",
        plugins: [vue(), tailwindcss(), VitePWA(pwaOptions), appFramePolicy(), bundledPackages(packages), licenseList(packages, root, serviceWorker)],
        resolve: {
            alias: [
                { find: "@", replacement: fileURLToPath(new URL("./src", import.meta.url)) },
                // y-monaco imports the pre-0.5x path, which monaco-editor's export map no longer
                // resolves; point it at the same module the loader uses (one Monaco instance).
                {
                    find: /^monaco-editor\/esm\/vs\/editor\/editor\.api(\.js)?$/,
                    replacement: fileURLToPath(new URL("./node_modules/monaco-editor/esm/vs/editor/editor.api.js", import.meta.url)),
                },
            ],
        },
        server: {
            port: 5173,
            proxy: { "/api": { ...proxy, ws: true }, "/mcp": proxy, "/git": proxy },
            // Tests read the docs pages they keep in step (`../docs/agents/*.md?raw`) and, under
            // Vitest only, the nginx template whose frame policy they check (`../infra/nginx`) and the
            // backend's language table: the dev server itself never serves infra or backend files.
            fs: { allow: [".", "../docs", ...(mode === "test" ? ["../infra/nginx", "../backend/src/sqa_papers/sources/resolve"] : [])] },
        },
        // Monaco's editor worker is bundled as an ES module worker (`?worker` in monaco/setup.ts).
        worker: { format: "es" as const, plugins: () => [bundledPackages(packages)] },
        build: {
            chunkSizeWarningLimit: 2000,
            rolldownOptions: {
                output: {
                    // Shiki's grammars in a folder of their own, which the service worker leaves out.
                    chunkFileNames: (chunk) => (chunk.moduleIds.some((id) => id.includes("/@shikijs/langs/")) ? "assets/grammars/[name]-[hash].js" : "assets/[name]-[hash].js"),
                },
            },
        },
        test: {
            environment: "jsdom",
            include: ["src/**/*.test.ts"],
            // svg2pdf.js's main entry is a UMD bundle that misses jsPDF under Node; inlined, Vite takes its ES build.
            server: { deps: { inline: ["svg2pdf.js"] } },
        },
    };
});
