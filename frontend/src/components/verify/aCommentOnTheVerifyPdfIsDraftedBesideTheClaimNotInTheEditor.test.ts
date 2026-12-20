// Guard: a text selection in the Verify view's manuscript PDF offers comment / link claim / suggest
// edit / needs evidence like the editor's PDF. The selection is placed in the LaTeX source the same way (SyncTeX, the
// selected words) without opening the editor: the source is the open editor's text or the server's.
// The draft's form opens in the Verify view; the review margin stays as it was. Share-link guests read the
// Claims area: their selection offers no drafts.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref, shallowRef } from "vue";
import { createPinia, setActivePinia } from "pinia";
import * as Y from "yjs";
import { parseSyncTex } from "@/lib/synctex";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { reviewMargin } from "@/lib/annotations/margin";
import type { PdfSelection } from "@/components/pdf/selection";
import type { EditorSession } from "@/components/editor/shell/session";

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
vi.mock("@/lib/synctex", async (orig) => ({ ...(await orig<typeof import("@/lib/synctex")>()), loadSyncTex: async () => SYNC }));
const { useVerifyPdfDrafts } = await import("./useVerifyPdfDrafts");

const TEXT = "\\section{A}\nfirst line of text\nsecond line of text\n";
const SELECTION: PdfSelection = { text: "second line", from: 0, to: 11, start: { page: 1, x: 74, y: 109 }, end: { page: 1, x: 140, y: 109 } };

function setup(role: string, ytext: Y.Text | null = null, shareToken: string | null = null) {
    const session = {
        files: ref([{ id: "f1", path: "main.tex", kind: "text", generated: false, updated_at: "v7" }]),
        ctx: { role: ref(role), getYText: () => ytext, shareToken },
        api: { rawUrl: (id: string, v: string) => `/raw/${id}?v=${v}` },
    } as unknown as EditorSession;
    const fetched = vi.fn(async () => new Response(TEXT));
    vi.stubGlobal("fetch", fetched);
    const flash = vi.fn();
    const drafts = useVerifyPdfDrafts({ session: shallowRef(session), synctexUrl: ref("/synctex"), positionsUrl: ref(null), flash });
    return { drafts, fetched, flash };
}

describe("a comment on the Verify PDF", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        reviewMargin.setOpen(false);
    });

    it("is drafted on its source passage read from the server, its form in the Verify view", async () => {
        const { drafts, fetched, flash } = setup("commenter");
        expect(drafts.kinds.value).toEqual(["comment", "needsEvidence"]); // a commenter: no claims, no edits
        expect(await drafts.start("comment", SELECTION)).toBe(true);
        expect(flash).not.toHaveBeenCalled();
        expect(fetched).toHaveBeenCalledWith("/raw/f1?v=v7", { credentials: "include" });
        const store = useAnnotationsStore();
        const start = TEXT.indexOf("second line");
        expect(store.draft).toEqual({ kind: "comment", quote: "second line", path: "main.tex", range: { file_id: "f1", start, end: start + 11 } });
        expect(drafts.draft.value).toStrictEqual(store.draft);
        expect(reviewMargin.open).toBe(false);
        store.draft = null; // saved or cancelled
        expect(drafts.draft.value).toBeNull();
    });

    it("takes the open editor's text and its sticky positions when the file is open", async () => {
        const doc = new Y.Doc();
        const ytext = doc.getText("t");
        ytext.insert(0, TEXT);
        const { drafts, fetched } = setup("editor", ytext);
        expect(drafts.kinds.value).toEqual(["comment", "claim", "suggest", "needsEvidence"]);
        await drafts.start("suggest", SELECTION);
        expect(fetched).not.toHaveBeenCalled();
        expect(useAnnotationsStore().draft?.range.rel_start).toBeTruthy();
    });

    it("offers a share-link guest nothing, whatever the link's role", () => {
        expect(setup("editor", null, "tok").drafts.kinds.value).toEqual([]);
    });

    it("says why when the selection is not in the source", async () => {
        const { drafts, flash } = setup("editor");
        expect(await drafts.start("comment", { ...SELECTION, text: "words that are nowhere" })).toBe(false);
        expect(flash).toHaveBeenCalledWith("editor.pdf.selectionNotFound");
        expect(useAnnotationsStore().draft).toBeNull();
    });
});
