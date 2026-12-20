// Guard: the Claims area holds what Literature's Claims tab offered (docs/guide/verifying-claims.md).
// Beside the review filter it narrows by the checker's status and the file; "Citations without claim"
// is a filter that lists cite sites and no queue item; on the current claim it checks again now
// ("Checking…", then the verdict or why it failed), suggests evidence (a linked candidate leaves the
// list), removes an evidence item and deletes the claim, moving on to the next item.
import { describe, expect, it, vi } from "vitest";
import { computed, ref } from "vue";
import { checkerCounts, itemFiles, matchesRefine } from "@/lib/annotations/claimFilters";
import { matchesFilter } from "@/lib/annotations/review";
import type { Claim, ClaimStatus, VerifyItem } from "@/lib/annotations/types";
import { queueStart } from "./useVerifyHistory";
import { useClaimEdits } from "./useClaimEdits";
import type { useVerifyQueue } from "./useVerifyQueue";

const anchor = (file: string) => ({ id: "a", file_id: file, path: `${file}.tex`, start: 0, end: 5, quote: "Hello", state: "ok" as const, confidence: 1, rel_start: null, rel_end: null });
const claim = (id: string, status: ClaimStatus, file = "main"): VerifyItem => ({
    id, anchor: anchor(file), kind: "citation", cite_keys: [], status, verdict: null, note: "", evidence: [], updated_at: "",
    review: { state: "unverified", status: "unverified", note: "", by: null, at: null }, check: null, type: "claim", context: null,
});
const mark: VerifyItem = { id: "m1", anchor: anchor("intro"), sentence: "Hello", note: "", written_via: "user", set_by: null, created_at: "", type: "statement", context: null };

describe("the Claims area's filters", () => {
    const items = [claim("c1", "supported"), claim("c2", "partial", "intro"), claim("c3", "partial"), mark];

    it("narrows by the checker's status (a needs-evidence mark has none) and by file", () => {
        const ids = (status: ClaimStatus | null, file: string | null) => items.filter((i) => matchesRefine(i, { status, file })).map((i) => i.id);
        expect(ids(null, null)).toEqual(["c1", "c2", "c3", "m1"]);
        expect(ids("partial", null)).toEqual(["c2", "c3"]);
        expect(ids(null, "intro")).toEqual(["c2", "m1"]);
        expect(ids("partial", "main")).toEqual(["c3"]);
        expect(checkerCounts(items)).toMatchObject({ supported: 1, partial: 2, unchecked: 0 });
    });

    it("offers the files of the claims and of the cite sites, by path", () => {
        expect(itemFiles(items, [{ file_id: "rw", path: "related.tex" }])).toEqual([
            { id: "intro", path: "intro.tex" }, { id: "main", path: "main.tex" }, { id: "rw", path: "related.tex" },
        ]);
    });

    it("names a file by the project's path when its claims come without one, never by its id", () => {
        const bare = { ...claim("c9", "supported", "app"), anchor: { ...anchor("app"), path: "" } } as VerifyItem;
        expect(itemFiles([bare], [], (id) => (id === "app" ? "sections/approach.tex" : ""))).toEqual([{ id: "app", path: "sections/approach.tex" }]);
    });

    it("lists cite sites, not queue items, under \"Citations without claim\", and keeps it in the address", () => {
        expect(items.some((i) => matchesFilter(i, "citations"))).toBe(false);
        expect(queueStart({ filter: "citations" })).toMatchObject({ item: null, filter: "citations" });
    });
});

function fakeQueue(api: Record<string, ReturnType<typeof vi.fn>>) {
    const current = ref<VerifyItem | null>(claim("c1", "partial"));
    const q = {
        a: { store: { api: () => ({ claims: api }), confirmPosition: vi.fn(async () => true) } },
        current: computed(() => current.value),
        replace: vi.fn((item: VerifyItem) => (current.value = item)),
        refresh: vi.fn(),
        advance: vi.fn(),
        addEvidence: vi.fn(async () => undefined),
        guarded: vi.fn(async (fn: () => Promise<unknown>) => (await fn(), true)),
    };
    return { q: q as unknown as ReturnType<typeof useVerifyQueue>, raw: q };
}

describe("the current claim, edited in the Claims area", () => {
    it("shows Checking… while the checker runs, then its verdict, or why it failed", async () => {
        let answer!: (c: Claim) => void;
        const check = vi.fn(() => new Promise<Claim>((r) => (answer = r)));
        const { q, raw } = fakeQueue({ check });
        const edits = useClaimEdits(q);
        const run = edits.check();
        expect(edits.checks.get("c1")).toEqual({ running: true, error: null });
        answer({ ...(claim("c1", "supported") as Claim) });
        await run;
        expect(edits.checks.has("c1")).toBe(false);
        expect(raw.replace).toHaveBeenCalledWith(expect.objectContaining({ id: "c1", status: "supported", type: "claim" }));
        check.mockRejectedValueOnce(new Error("model down"));
        await edits.check();
        expect(edits.checks.get("c1")).toEqual({ running: false, error: "model down" });
    });

    it("suggests evidence and drops a candidate once it is linked", async () => {
        const found = [{ paper_ref: "arxiv:1", item_key: "s:1", text: "a", score: 0.9, locator: null }, { paper_ref: "arxiv:1", item_key: "s:2", text: "b", score: 0.5, locator: null }];
        const { q, raw } = fakeQueue({ suggestEvidence: vi.fn(async () => found) });
        const edits = useClaimEdits(q);
        await edits.suggest();
        expect(edits.candidates.get("c1")).toHaveLength(2);
        await edits.addCandidate("arxiv:1", "s:1");
        expect(raw.addEvidence).toHaveBeenCalledWith("arxiv:1", "s:1");
        expect(edits.candidates.get("c1")?.map((c) => c.item_key)).toEqual(["s:2"]);
    });

    it("removes a paper item or a source span by its address, and deletes the claim moving on", async () => {
        const api = { removeEvidence: vi.fn(async () => undefined), removeEvidenceAt: vi.fn(async () => undefined), remove: vi.fn(async () => undefined) };
        const { q, raw } = fakeQueue(api);
        const edits = useClaimEdits(q);
        await edits.removeEvidence({ paper_id: "p1", paper_ref: "arxiv:1", title: null, item_key: "s:1", kind: "sentence", text: null, locator: null, file_id: null });
        expect(api.removeEvidence).toHaveBeenCalledWith("c1", "p1", "s:1");
        await edits.removeEvidence({ type: "source", address: "src:code#L1-L2" } as never);
        expect(api.removeEvidenceAt).toHaveBeenCalledWith("c1", "src:code#L1-L2");
        expect(raw.refresh).toHaveBeenCalledWith("c1");
        await edits.remove();
        expect(api.remove).toHaveBeenCalledWith("c1");
        expect(raw.advance).toHaveBeenCalled();
        expect(raw.refresh).toHaveBeenLastCalledWith(null);
    });
});
