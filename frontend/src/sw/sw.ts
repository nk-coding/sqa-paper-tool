/**
 * The app's service worker (vite-plugin-pwa `injectManifest`, options in vite.config.ts; rationale in
 * docs/develop/deployment.md, "Caching and the service worker").
 *
 * - Page loads go to the server first (`freshPage`): a new deploy is loaded at once, with no
 *   "reload" notice; the precached `index.html` answers only offline or on a 5xx.
 * - Everything else of the build has a content hash in its name and comes from the precache.
 * - Backend paths and draw.io are never answered here: API, auth, SSE, websockets, PDFs and git
 *   always reach the server.
 * - A new worker takes over at once and drops the old precache; an old page that then misses a lazy
 *   chunk reloads itself once (src/pwa/index.ts).
 */
import { clientsClaim } from "workbox-core";
import { cleanupOutdatedCaches, matchPrecache, precacheAndRoute, type PrecacheEntry } from "workbox-precaching";
import { NavigationRoute, registerRoute } from "workbox-routing";
import { BACKEND_PATHS, DRAWIO_PATHS } from "../pwa/backendPaths";
import { freshPage } from "../pwa/freshPage";

declare const self: ServiceWorkerGlobalScope & { __WB_MANIFEST: (PrecacheEntry | string)[] };

void self.skipWaiting();
clientsClaim();
cleanupOutdatedCaches();

// Registered before the precache route, which would otherwise answer "/" from the cache.
registerRoute(
    new NavigationRoute(({ request }) => freshPage(request, (r) => fetch(r), () => matchPrecache("index.html")), {
        denylist: [BACKEND_PATHS, DRAWIO_PATHS],
    }),
);
precacheAndRoute(self.__WB_MANIFEST);
