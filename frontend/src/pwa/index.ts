/// <reference types="vite-plugin-pwa/client" />
/**
 * The service worker of production builds (source src/sw/sw.ts, options in vite.config.ts; rationale
 * in docs/develop/deployment.md). Imported once from main.ts.
 *
 * Page loads ask the server first, so the next load after a deploy is the new version: there is no
 * "reload" notice, and an open page is never reloaded under the user's hands (`onNeedReload` does
 * nothing). Should an open page of the old version need a lazy chunk that is gone (the deploy replaced
 * it on the server, the new worker dropped it from the cache), it reloads itself, once: the same
 * happens after a deploy without a service worker.
 */
import { registerSW } from "virtual:pwa-register";
import { router } from "@/router";

const RELOADED_AT = "sqa.pwa.reloadedAt";

/** Loads `url` in full, unless that already happened in the last 10 s (no reload loop). */
function reloadOnce(url: string): boolean {
    const last = Number(sessionStorage.getItem(RELOADED_AT) || 0);
    if (Date.now() - last < 10_000) return false;
    sessionStorage.setItem(RELOADED_AT, String(Date.now()));
    window.location.assign(url);
    return true;
}

const isChunkError = (err: unknown) =>
    err instanceof Error && /dynamically imported module|module script failed|Unable to preload/i.test(err.message);

function setupPwa(): void {
    if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
    // Registers on window load, so the precache download does not compete with the entry chunk.
    registerSW({ onNeedReload: () => {} });
    window.addEventListener("vite:preloadError", (event) => {
        if (reloadOnce(window.location.href)) event.preventDefault();
    });
    router.onError((err, to) => {
        if (isChunkError(err)) reloadOnce(to.fullPath);
    });
}

setupPwa();
