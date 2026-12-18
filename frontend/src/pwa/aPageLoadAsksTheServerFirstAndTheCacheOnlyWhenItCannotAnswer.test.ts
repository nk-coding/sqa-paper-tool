// Guard (docs/develop/deployment.md, "Caching and the service worker"): a page load is answered by
// the server's index.html, so a deploy is loaded at once and no "new version, reload" notice is
// needed; the precached copy answers only offline or while the server answers 5xx. The worker
// registers this route before the precache route, which would answer "/" from the cache.
import { describe, expect, it, vi } from "vitest";
import { freshPage } from "./freshPage";
import workerSource from "../sw/sw.ts?raw";

const request = new Request("https://example.test/p/1/files", { mode: "same-origin" });
const page = (body: string, status = 200) => new Response(body, { status });

describe("a page load through the service worker", () => {
    it("gets the server's page, without touching the cache", async () => {
        const cached = vi.fn(async () => page("old"));
        const res = await freshPage(request, async () => page("new"), cached);
        expect(await res.text()).toBe("new");
        expect(cached).not.toHaveBeenCalled();
    });

    it("gets the cached page when the network fails", async () => {
        const res = await freshPage(request, async () => Promise.reject(new TypeError("offline")), async () => page("old"));
        expect(await res.text()).toBe("old");
    });

    it("gets the cached page while the server answers 5xx, and the server's answer without one", async () => {
        expect(await (await freshPage(request, async () => page("bad gateway", 502), async () => page("old"))).text()).toBe("old");
        expect((await freshPage(request, async () => page("bad gateway", 502), async () => undefined)).status).toBe(502);
    });

    it("passes a 4xx through (the server's answer, not an old page)", async () => {
        const res = await freshPage(request, async () => page("gone", 404), async () => page("old"));
        expect(res.status).toBe(404);
    });

    it("fails like the network when offline and nothing is cached", async () => {
        await expect(freshPage(request, async () => Promise.reject(new TypeError("offline")), async () => undefined)).rejects.toThrow("offline");
    });

    it("is registered before the precache route in the worker", () => {
        const source = workerSource;
        expect(source.indexOf("new NavigationRoute(")).toBeGreaterThan(-1);
        expect(source.indexOf("new NavigationRoute(")).toBeLessThan(source.indexOf("precacheAndRoute(self.__WB_MANIFEST)"));
    });
});
