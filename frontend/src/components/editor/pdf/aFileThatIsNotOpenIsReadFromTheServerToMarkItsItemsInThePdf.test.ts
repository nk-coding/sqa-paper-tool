// Guard (ADR 5 §4): in the PDF layout a card can be focused, and its passage marked in the PDF,
// without opening its source: a file that is not open is read from the server once per version.
import { describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";
import { markTarget, type MarkSource } from "./reviewMark";
import { useDocumentTexts } from "./useDocumentTexts";

const TEXT = "\\section{A}\nWe compare both families.\n";

function texts(open: Record<string, string> = {}) {
    const versions: Record<string, string> = { f1: "v1", f2: "v1" };
    const fetchText = vi.fn(async (id: string, v: string) => `${TEXT}% ${id} ${v}`);
    const t = useDocumentTexts({ live: (id) => open[id] ?? null, version: (id) => versions[id] ?? null, fetchText });
    return { ...t, fetchText, versions };
}
const flush = async () => {
    await Promise.resolve();
    await nextTick();
};

describe("texts of files that are not open", () => {
    it("are fetched once per version, and an open file's live text wins", async () => {
        const t = texts({ f2: "live" });
        expect(t.textOf("f1")).toBeNull();
        expect(t.textOf("f1")).toBeNull();
        await flush();
        expect(t.textOf("f1")).toBe(`${TEXT}% f1 v1`);
        expect(t.fetchText).toHaveBeenCalledTimes(1);
        expect(t.textOf("f2")).toBe("live");
        expect(t.arrived.value).toBe(1);
        t.versions.f1 = "v2";
        expect(t.textOf("f1")).toBeNull();
        await flush();
        expect(t.textOf("f1")).toBe(`${TEXT}% f1 v2`);
        expect(t.fetchText).toHaveBeenCalledTimes(2);
        expect(t.textOf("unknown")).toBeNull();
    });

    it("let the focused item of a closed file be marked in the PDF", async () => {
        const t = texts();
        const start = TEXT.indexOf("both");
        const src: MarkSource = {
            focus: { kind: "thread", id: "t1", nonce: 1 },
            threads: [{ id: "t1", anchor: { id: "a1", file_id: "f1", path: "main.tex", start, end: start + 4, quote: "both", state: "ok", confidence: 1, rel_start: null, rel_end: null } }],
            claims: [], suggestions: [], liveRange: () => null,
        };
        expect(markTarget(src, t.textOf)).toBeNull();
        await flush();
        expect(markTarget(src, t.textOf)).toMatchObject({ path: "main.tex", from: 2, to: 2, text: "both", anchorId: "a1" });
    });
});
