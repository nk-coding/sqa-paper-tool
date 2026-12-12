/**
 * The path prefix the app is served under: "" at the root of its host, e.g. "/paper" behind a
 * gateway that routes http://<ip>/paper to it. The frontend image's nginx writes it into
 * index.html's `<base href>` when the container starts (BASE_PATH, infra/nginx/default.conf.template);
 * relative URLs (assets, icons, the manifest, the service worker) follow that element, and
 * everything that builds an absolute app URL (router, API, websockets, URLs handed to agents)
 * starts from {@link BASE_PATH}. docs/develop/deployment.md, "Serving under a path".
 */

/** The prefix of a `<base href>` (absolute URL): its path without the trailing slash. */
export function basePathOf(baseHref: string | null | undefined): string {
    if (!baseHref) return "";
    return new URL(baseHref).pathname.replace(/\/+$/, "");
}

/** Only an explicit `<base>` counts: without one, `document.baseURI` is the page's own URL. */
export const BASE_PATH = typeof document === "undefined" ? "" : basePathOf(document.querySelector("base")?.href);

/** The app's absolute root URL (origin + prefix, no trailing slash), e.g. for agent configs. */
export function appRoot(origin: string = window.location.origin): string {
    return `${origin}${BASE_PATH}`;
}
