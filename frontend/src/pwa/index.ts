/// <reference types="vite-plugin-pwa/client" />
/**
 * The service worker of production builds (vite-plugin-pwa / Workbox, options in vite.config.ts;
 * rationale in docs/develop/deployment.md). Imported once from main.ts.
 *
 * As in HyLiMo: `autoUpdate` — a new deploy installs in the background, takes over at once and
 * drops the old precache. Unlike HyLiMo the page is not reloaded under the user's hands (an editor
 * with open dialogs and half-typed chat input); a small toast offers the reload instead. Should the
 * old page then need a lazy chunk that is gone (the deploy replaced it on the server, the new
 * worker dropped it from the cache), the page reloads itself, once: the same happens after a
 * deploy without a service worker.
 */
import { createApp } from "vue";
import { registerSW } from "virtual:pwa-register";
import { router } from "@/router";
import UpdateToast from "./UpdateToast.vue";

const RELOADED_AT = "sqa.pwa.reloadedAt";

function showUpdateToast(): void {
    if (document.getElementById("pwa-update")) return;
    const host = Object.assign(document.createElement("div"), { id: "pwa-update" });
    document.body.append(host);
    const toast = createApp(UpdateToast, {
        onReload: () => window.location.reload(),
        onDismiss: () => {
            toast.unmount();
            host.remove();
        },
    });
    toast.mount(host);
}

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
    registerSW({ onNeedReload: showUpdateToast });
    window.addEventListener("vite:preloadError", (event) => {
        if (reloadOnce(window.location.href)) event.preventDefault();
    });
    router.onError((err, to) => {
        if (isChunkError(err)) reloadOnce(to.fullPath);
    });
}

setupPwa();
