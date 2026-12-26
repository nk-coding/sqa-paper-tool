import { describe, expect, it } from "vitest";
import { hoverMarkdown } from "@/lib/annotations/review";
import type { Claim, SourceEvidence } from "@/lib/annotations/types";
import { evidenceAddressOf, evidenceSpan, evidenceTitle, sourceEvidenceChanged } from "@/lib/sources/evidence";
import { sourcePills } from "./kinds";
import { previousVersion, versionNamed } from "./useSourceView";

const span = (over: Partial<SourceEvidence> = {}): SourceEvidence => ({
    type: "source", address: "src:eval-py@bbbbbbbbbbbb#L3-L4", kind: "code", source_id: "s", source_key: "eval-py", name: "eval.py",
    format: "python", path: null, selector: "L3-L4", version: "bbbbbbbbbbbb", version_seq: 2, version_id: "v2", locator: { kind: "lines", start: 3, end: 4 },
    state: "current", removed: false, prev_version: null, prev_selector: null, confidential: false, text: "x = 1", ...over,
});

describe("source evidence in claim cards and hovers", () => {
    it("reads as the source's name and its span, the whole source when there is no selector", () => {
        expect(evidenceTitle(span())).toBe("eval.py");
        expect(evidenceTitle(span({ detail: "repo/code" }))).toBe("eval.py (repo/code)");
        expect(evidenceSpan(span(), "whole")).toBe("L3-L4");
        expect(evidenceSpan(span({ selector: "" }), "whole")).toBe("whole");
        expect(evidenceAddressOf(span())).toBe("src:eval-py@bbbbbbbbbbbb#L3-L4");
        const claim = { id: "c", anchor: { id: "a", file_id: "f", path: "m.tex", start: 0, end: 1, quote: "q", state: "ok", confidence: 1, rel_start: null, rel_end: null },
            kind: "free", cite_keys: [], status: "unchecked", verdict: null, note: "", evidence: [span()], updated_at: "" } as Claim;
        expect(hoverMarkdown(claim, (k) => k, false)).toContain("eval\\.py · `L3-L4`");
    });

    it("is changed only when a newer version changed the span, never when lost", () => {
        expect(sourceEvidenceChanged(span())).toBe(false);
        expect(sourceEvidenceChanged(span({ prev_version: "aaaaaaaaaaaa", prev_selector: "L3-L4" }))).toBe(true);
        expect(sourceEvidenceChanged(span({ prev_version: "aaaaaaaaaaaa", state: "lost" }))).toBe(false);
    });
});

describe("a source row", () => {
    const brief = (over = {}) => ({ head: { seq: 3 }, confidential: false, citations: { current: 2, lost: 0, claims: 2, changed: 0 }, ...over });

    it("shows v3, then confidential, changed upstream and lost only when they apply", () => {
        expect(sourcePills(brief()).map((p) => p.id)).toEqual(["version"]);
        expect(sourcePills(brief({ confidential: true, citations: { current: 1, lost: 1, claims: 2, changed: 1 } })).map((p) => [p.id, p.n]))
            .toEqual([["version", 3], ["confidential", undefined], ["changed", 1], ["lost", 1]]);
        expect(sourcePills(brief({ head: null }))).toEqual([]);
    });
});

describe("the source view's version query", () => {
    const versions = [3, 2, 1].map((seq) => ({ id: `v${seq}`, version: `${seq}`.repeat(12), seq, size: 1, mime: "", meta: {}, created_at: "", created_via: "user", head: seq === 3 }));

    it("names a version by its hash (or a prefix) or by v<n>, the head by nothing, and compares with the one before", () => {
        expect(versionNamed(versions, "")?.seq).toBe(3);
        expect(versionNamed(versions, "v2")?.seq).toBe(2);
        expect(versionNamed(versions, "111111")?.seq).toBe(1);
        expect(versionNamed(versions, "ffffff")).toBeNull();
        expect(previousVersion(versions, versions[0])?.seq).toBe(2);
        expect(previousVersion(versions, versions[2])).toBeNull();
    });
});
