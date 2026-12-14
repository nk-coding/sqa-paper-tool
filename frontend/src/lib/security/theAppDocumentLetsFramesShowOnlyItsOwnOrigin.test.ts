import { describe, expect, it } from "vitest";
import nginx from "../../../../infra/nginx/default.conf.template?raw";
import viteConfig from "../../../vite.config.ts?raw";
import { APP_FRAME_POLICY } from "./framePolicy";

/** The SPA's `location /` block of the nginx template. */
function spaLocation(conf: string): string {
    const start = conf.indexOf("location / {");
    return conf.slice(start, conf.indexOf("}", start));
}

describe("the app document lets frames show only its own origin", () => {
    it("nginx sends the frame policy with the SPA document", () => {
        expect(spaLocation(nginx)).toContain(`add_header Content-Security-Policy "${APP_FRAME_POLICY}"`);
    });

    it("the Vite dev and preview servers send it too", () => {
        expect(viteConfig).toMatch(/plugins: \[[^\]]*appFramePolicy\(\)/);
        expect(viteConfig).toMatch(/configureServer: \(server\) => void server\.middlewares\.use\(policy\)/);
        expect(viteConfig).toMatch(/configurePreviewServer: \(server\) => void server\.middlewares\.use\(policy\)/);
        expect(APP_FRAME_POLICY).toBe("frame-src 'self'");
    });
});
