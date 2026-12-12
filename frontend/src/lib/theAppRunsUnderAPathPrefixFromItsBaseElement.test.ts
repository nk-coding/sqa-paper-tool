import { describe, expect, it } from "vitest";
import { defaultWsBase } from "@/lib/collab";
import { BACKEND_PATHS } from "@/pwa/backendPaths";
import { basePathOf } from "./basePath";

/**
 * The app served under a path prefix (BASE_PATH, e.g. /paper behind a gateway): index.html's
 * `<base href>` names it (the image's nginx writes it), and every absolute app URL starts from it
 * (lib/basePath.ts). The scan keeps new root-absolute URLs (`"/api/…"`, `src="/…"`) out of the
 * code: they would leave the prefix.
 */
describe("the app's path prefix", () => {
    it("comes from the base element: none or / is the root, a path is the prefix", () => {
        expect(basePathOf(null)).toBe("");
        expect(basePathOf("http://192.0.2.10/")).toBe("");
        expect(basePathOf("http://192.0.2.10/paper/")).toBe("/paper");
        expect(basePathOf("https://h.example/apps/paper/")).toBe("/apps/paper");
    });

    it("prefixes the live-document websockets", () => {
        expect(defaultWsBase({ protocol: "https:", host: "h.example" }, "/paper")).toBe("wss://h.example/paper");
        expect(defaultWsBase({ protocol: "http:", host: "192.0.2.10" }, "")).toBe("ws://192.0.2.10");
    });

    it("leaves backend paths under the prefix to the server, app routes to the service worker", () => {
        for (const path of ["/paper/api/auth/me", "/paper/mcp", "/apps/paper/git/s/t/p.git/info/refs"]) {
            expect(BACKEND_PATHS.test(path), path).toBe(true);
        }
        for (const path of ["/paper/", "/paper/login", "/paper/p/1/files", "/paper/s/tok/related", "/paper/apiary"]) {
            expect(BACKEND_PATHS.test(path), path).toBe(false);
        }
    });
});

const sources = import.meta.glob<string>(["/src/**/*.{ts,vue}", "!/src/**/*.test.ts"], {
    query: "?raw", import: "default", eager: true,
});

/** Root-absolute URLs in code (not comments): API calls, assets, icons. App routes ("/p/…") go
 *  through the router, which knows the prefix, and stay allowed. */
const ROOT_ABSOLUTE = /(["'`])\/(api|mcp|git|assets|favicon|icon-|apple-touch|site\.webmanifest|sw\.js)\b|\bsrc="\/(?!\/)/;

/** Paths handed to the API helpers are relative to API_BASE (`req("/git")` = …/projects/<id>/git). */
const API_HELPER = /\b(req|request|apiUrl|directUrl|writingRequest)(<[^>]*>)?\(\s*["'`]\//;

function code(src: string): string {
    return src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/.*$/gm, "$1").replace(/<!--[\s\S]*?-->/g, "");
}

describe("no root-absolute URLs", () => {
    it("builds every API, asset and icon URL from the prefix", () => {
        const offenders = Object.entries(sources)
            .filter(([file]) => !file.endsWith("/lib/basePath.ts"))
            .flatMap(([file, src]) => code(src).split("\n").filter((line) => ROOT_ABSOLUTE.test(line) && !API_HELPER.test(line)).map((line) => `${file}: ${line.trim()}`));
        expect(offenders).toEqual([]);
    });
});
