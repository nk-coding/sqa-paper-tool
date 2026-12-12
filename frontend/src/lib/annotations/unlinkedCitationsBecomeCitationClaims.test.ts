import { describe, expect, it } from "vitest";
import { scanToClaimBody, unlinkedSites } from "./scan";
import type { ScanSite } from "./types";

const site = (over: Partial<ScanSite>): ScanSite => ({
    file_id: "f1", path: "a.tex", start: 0, end: 10, line: 1, sentence: "S \\cite{k}.", keys: ["k"], claim_id: null, ...over,
});

describe("unlinked citations", () => {
    it("lists only cite sites without a claim, by path and line", () => {
        const out = unlinkedSites([
            site({ path: "b.tex", line: 2 }),
            site({ path: "a.tex", line: 9, claim_id: "c1" }),
            site({ path: "a.tex", line: 5 }),
        ]);
        expect(out.map((s) => `${s.path}:${s.line}`)).toEqual(["a.tex:5", "b.tex:2"]);
    });
    it("turns a site into a citation claim body over its sentence", () => {
        expect(scanToClaimBody(site({ start: 4, end: 30 }))).toEqual({ file_id: "f1", start: 4, end: 30, kind: "citation" });
    });
    it("adds sticky positions when the file is open", () => {
        const body = scanToClaimBody(site({ start: 4, end: 30 }), (f, s, e) => ({ rel_start: `${f}@${s}`, rel_end: `${f}@${e}` }));
        expect(body).toMatchObject({ rel_start: "f1@4", rel_end: "f1@30", kind: "citation" });
        expect(scanToClaimBody(site({}), () => null)).not.toHaveProperty("rel_start");
    });
});
