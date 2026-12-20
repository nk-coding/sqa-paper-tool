// @vitest-environment node
import { describe, expect, it, vi } from "vitest";
import { nextTick, reactive, ref } from "vue";
import { sentenceTarget } from "@/components/verify/useSentenceMark";
import type { Anchor, VerifyItem } from "@/lib/annotations/types";
import { parseSyncTex } from "@/lib/synctex";
import type { EditorLayout } from "@/lib/writing/prefs";
import { followMark, markTarget, useReviewMark, type MarkSource } from "./reviewMark";

const PT = 65781.76;
const sp = (pt: number) => Math.round(pt * PT);

/** main.tex: line 2 on page 1, line 3 on page 2. */
const SYNC = parseSyncTex([
    "SyncTeX Version:1", "Input:1:./main.tex", "Output:pdf", "X Offset:0", "Y Offset:0", "Content:",
    "{1", `[1,1:0,${sp(700)}:${sp(500)},${sp(600)},0`, `(1,2:${sp(72)},${sp(100)}:${sp(400)},${sp(8)},0`, `x1,2:${sp(72)},${sp(100)}`, ")", "]", "}1",
    "{2", `[1,1:0,${sp(700)}:${sp(500)},${sp(600)},0`, `(1,3:${sp(72)},${sp(90)}:${sp(400)},${sp(8)},0`, `x1,3:${sp(72)},${sp(90)}`, ")", "]", "}2",
].join("\n"));

const TEXT = "\\section{Intro}\nThe first sentence.\nThe second one \\cite{x}.\n";

function anchor(start: number, end: number, state: Anchor["state"] = "ok"): Anchor {
    return { id: "a", file_id: "f1", path: "main.tex", start, end, quote: TEXT.slice(start, end), state, confidence: 1, rel_start: null, rel_end: null };
}

function source(): MarkSource {
    return reactive({
        focus: null as MarkSource["focus"],
        threads: [{ id: "t1", anchor: anchor(16, 59) }, { id: "t2", anchor: anchor(16, 20, "orphaned") }],
        claims: [],
        suggestions: [],
        liveRange: () => null,
    });
}

// The SyncTeX is loaded through `loadSyncTex` in the app; here every URL answers with SYNC.
vi.mock("@/lib/synctex/load", () => ({ loadSyncTex: async () => SYNC, gunzipText: async () => "" }));

const settle = async () => {
    for (let i = 0; i < 4; i++) await nextTick();
};

describe("selecting a review item marks its passage in the pdf", () => {
    it("maps the focused item to its source lines and text; nothing for orphans or closed files", () => {
        const src = source();
        expect(markTarget(src, () => TEXT)).toBeNull();
        src.focus = { kind: "thread", id: "t1", nonce: 7 };
        expect(markTarget(src, () => TEXT)).toMatchObject({ path: "main.tex", from: 2, to: 3, tone: "thread", nonce: 7 });
        expect(markTarget(src, () => TEXT)?.text).toBe("The first sentence.\nThe second one \\cite{x}");
        expect(markTarget(src, () => null)).toBeNull();
        src.focus = { kind: "thread", id: "t2", nonce: 8 };
        expect(markTarget(src, () => TEXT)).toBeNull();
    });

    it("marks every page the passage reaches, and clears the mark on deselect", async () => {
        const src = source();
        const layout = ref<EditorLayout>("both");
        const url = ref<string | null>("u1");
        const mark = useReviewMark({ source: src, layout, synctexUrl: url, textOf: () => TEXT });
        src.focus = { kind: "thread", id: "t1", nonce: 1 };
        await settle();
        expect(mark.value?.pages.map((p) => p.page)).toEqual([1, 2]);
        expect(mark.value?.segments).toEqual(["The first sentence. The second one", ""]);
        expect(mark.value?.tone).toBe("thread");
        src.focus = null;
        await settle();
        expect(mark.value).toBeNull();
    });

    it("marks an item focused from another view before its list had loaded, once the list arrives", async () => {
        const src = source();
        const threads = src.threads;
        src.threads = []; // Verify or Related work focused it; the editor's store is still loading
        const mark = useReviewMark({ source: src, layout: ref<EditorLayout>("both"), synctexUrl: ref("u1"), textOf: () => TEXT });
        src.focus = { kind: "thread", id: "t1", nonce: 9 };
        await settle();
        expect(mark.value).toBeNull();
        src.threads = threads;
        await settle();
        expect(mark.value?.nonce).toBe(9);
    });

    it("does nothing in the source-only layout and keeps the nonce when a new build arrives", async () => {
        const src = source();
        const layout = ref<EditorLayout>("source");
        const url = ref<string | null>("u1");
        const mark = useReviewMark({ source: src, layout, synctexUrl: url, textOf: () => TEXT });
        src.focus = { kind: "thread", id: "t1", nonce: 5 };
        await settle();
        expect(mark.value).toBeNull();
        layout.value = "both";
        await settle();
        expect(mark.value?.nonce).toBe(5);
        url.value = "u2";
        await settle();
        expect(mark.value?.nonce).toBe(5);
    });

    it("fails quietly without SyncTeX or when it cannot be loaded", async () => {
        const url = ref<string | null>(null);
        const target = () => ({ path: "main.tex", from: 2, to: 2, text: "x", tone: "claim" as const, nonce: 1 });
        const missing = followMark([url], target, () => url.value, async () => SYNC);
        await settle();
        expect([missing.mark.value, missing.state.value]).toEqual([null, "none"]);
        const broken = followMark([url], target, () => "u", () => Promise.reject(new Error("404")));
        await settle();
        expect([broken.mark.value, broken.state.value]).toEqual([null, "none"]);
    });

    it("gives Verify mode the claim sentence's lines from the queue context", () => {
        const item = {
            id: "c1", type: "claim", anchor: anchor(16, 35), context: { line: 2, end_line: 2, lines: [] },
        } as unknown as VerifyItem;
        expect(sentenceTarget(item, 3)).toEqual({ path: "main.tex", from: 2, to: 2, text: "The first sentence.", tone: "claim", nonce: 3, anchorId: "a" });
        expect(sentenceTarget({ ...item, context: null } as VerifyItem, 3)).toBeNull();
    });
});
