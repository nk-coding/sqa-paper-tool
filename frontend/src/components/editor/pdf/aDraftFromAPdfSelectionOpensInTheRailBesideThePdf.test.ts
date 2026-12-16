// Guard (ADR 5 §6.2): with the review rail beside the PDF, a comment, claim or suggestion on a PDF
// selection opens its source in the background (the layout stays) and its draft card in the rail,
// level with where the selection began; without the rail, the file opens beside the PDF as before.
// The rail's draft place belongs to that draft only.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { createPinia, setActivePinia } from "pinia";
import { parseSyncTex } from "@/lib/synctex";
import { useAnnotationsStore } from "@/lib/annotations/store";
import type { PdfSelection } from "@/components/pdf/selection";
import { useSelectionDrafts } from "./useSelectionDrafts";

const PT = 65781.76;
const sp = (pt: number) => Math.round(pt * PT);
/** Page 1 of main.tex: source line 2 typeset at baseline 100, line 3 at 112. */
const SYNC = parseSyncTex([
    "SyncTeX Version:1", "Input:1:./main.tex", "Output:pdf", "Magnification:1000", "Unit:1", "X Offset:0", "Y Offset:0", "Content:",
    "{1", `[1,1:${sp(72)},${sp(700)}:${sp(400)},${sp(600)},0`,
    `(1,2:${sp(72)},${sp(100)}:${sp(400)},${sp(8)},${sp(2)}`, `x1,2:${sp(72)},${sp(100)}`, `x1,2:${sp(300)},${sp(100)}`, ")",
    `(1,3:${sp(72)},${sp(112)}:${sp(400)},${sp(8)},${sp(2)}`, `x1,3:${sp(72)},${sp(112)}`, `x1,3:${sp(300)},${sp(112)}`, ")",
    "]", "}1", "Postamble:",
].join("\n"));
const TEXT = "\\section{A}\nfirst line of text\nsecond line of text\n";
const SELECTION: PdfSelection = { text: "second line", from: 0, to: 11, start: { page: 1, x: 74, y: 109 }, end: { page: 1, x: 140, y: 109 } };

function setup(inRail: boolean) {
    const openSource = vi.fn(async (path: string, _opts?: { background?: boolean }) => ({
        file: { id: "f1", path, kind: "text", generated: false }, text: TEXT, ytext: null, show: vi.fn(),
    }));
    const session = { ctx: { role: ref("editor") }, openSource } as unknown as Parameters<typeof useSelectionDrafts>[0]["session"];
    const flash = vi.fn();
    const drafts = useSelectionDrafts({ session, syncTex: async () => SYNC, positionsUrl: ref(null), flash, inRail: () => inRail });
    return { drafts, openSource, flash };
}

describe("a draft from a PDF selection", () => {
    beforeEach(() => setActivePinia(createPinia()));

    it("opens in the rail beside the PDF, level with the selection, its source in the background", async () => {
        const { drafts, openSource, flash } = setup(true);
        await drafts.start("comment", SELECTION);
        expect(flash).not.toHaveBeenCalled();
        expect(openSource).toHaveBeenCalledWith("main.tex", { background: true });
        const store = useAnnotationsStore();
        expect(store.draft).toMatchObject({ kind: "comment", quote: "second line", range: { file_id: "f1", start: TEXT.indexOf("second") } });
        expect(drafts.draftPlace.value).toEqual({ page: 1, top: 104, x: 74, exact: true });
    });

    it("leaves the rail when another draft takes its place or it is gone", async () => {
        const { drafts } = setup(true);
        await drafts.start("comment", SELECTION);
        const store = useAnnotationsStore();
        store.startDraft({ kind: "comment", range: { file_id: "f1", start: 0, end: 4 }, quote: "\\sec", path: "main.tex" });
        expect(drafts.draftPlace.value).toBeNull();
        await drafts.start("claim", SELECTION);
        expect(drafts.draftPlace.value).not.toBeNull();
        store.draft = null;
        expect(drafts.draftPlace.value).toBeNull();
    });

    it("without the rail opens the file beside the PDF and the draft in the editor's margin", async () => {
        const { drafts, openSource } = setup(false);
        await drafts.start("suggest", SELECTION);
        expect(openSource).toHaveBeenCalledWith("main.tex", { background: false });
        expect(useAnnotationsStore().draft).toMatchObject({ kind: "suggest" });
        expect(drafts.draftPlace.value).toBeNull();
    });
});
