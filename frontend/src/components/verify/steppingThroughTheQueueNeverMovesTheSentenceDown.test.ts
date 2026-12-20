// @vitest-environment node
import { describe, expect, it } from "vitest";

/** In Verify's middle column the sentence (and its PDF) comes first: nothing that appears for some
 *  items only (a needs-evidence mark's note, drafts, errors) stands above it, so stepping through the queue
 *  never moves the PDF; the context line above it stays one line whatever the path. */
const { readFileSync } = (globalThis as unknown as {
    process: { getBuiltinModule(id: "node:fs"): { readFileSync(path: string, encoding: "utf8"): string } };
}).process.getBuiltinModule("node:fs");
const SRC = decodeURIComponent(new URL("../..", import.meta.url).pathname);
const read = (p: string) => readFileSync(SRC + p, "utf8");

describe("stepping through the queue never moves the sentence down", () => {
    it("puts nothing above the sentence pane in the middle column", () => {
        const view = read("views/project/VerifyView.vue");
        const body = view.slice(view.indexOf("data-verify-current"));
        const above = body.slice(body.indexOf("gap-3 p-3"), body.indexOf("<SentencePane"));
        expect(above.replace(/<!--[\s\S]*?-->/g, "")).not.toMatch(/<[a-zA-Z]/);
        expect(body.indexOf("<MarkDetails")).toBeGreaterThan(body.indexOf("data-verify-details"));
    });

    it("keeps the context line above the PDF on one line", () => {
        const pane = read("components/verify/SentencePane.vue");
        const line = /<p class="([^"]*)">\s*<span[^>]*>\{\{ t\("annotations\.verify\.inContext"\)/.exec(pane)?.[1] ?? "";
        expect(line).toContain("whitespace-nowrap");
        expect(pane).toMatch(/<span class="[^"]*truncate[^"]*">\{\{ item\.anchor\.path \}\}/);
    });
});
