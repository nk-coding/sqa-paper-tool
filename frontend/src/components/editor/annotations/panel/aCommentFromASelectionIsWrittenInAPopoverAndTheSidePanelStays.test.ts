import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { reviewMargin } from "@/lib/annotations/margin";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { editorDraftAnchor, POPOVER_DRAFTS, rectDraftAnchor } from "../editor/draftAnchor";
import layer from "../index.ts?raw";
import popover from "./DraftPopover.vue?raw";
import panel from "./ReviewPanel.vue?raw";
import pane from "../../pdf/PdfPane.vue?raw";

/** ADR 11 §4: Comment and Suggest edit are written at the selection; Link claim… and Needs evidence in the panel. */
describe("a comment from a selection is written in a popover, and the side panel stays as it was", () => {
    let detach = () => {};
    const opened = vi.fn();
    beforeEach(() => {
        setActivePinia(createPinia());
        opened.mockClear();
        detach = reviewMargin.attach(opened);
    });
    afterEach(() => detach());
    const range = { file_id: "f", start: 0, end: 4 };

    it("leaves the side panel alone for a draft with a popover, and opens the Review panel for the others", () => {
        const store = useAnnotationsStore();
        store.startDraft({ kind: "comment", range, quote: "text", path: "a.tex", at: rectDraftAnchor({ left: 1, top: 2, bottom: 3 }) });
        expect(opened).not.toHaveBeenCalled();
        store.startDraft({ kind: "claim", range, quote: "text", path: "a.tex" });
        expect(opened).toHaveBeenCalledWith(true);
        expect(POPOVER_DRAFTS).toEqual(["comment", "suggest"]);
    });

    it("anchors the editor's popover at the selection, following its scrolling, and hides it out of view", () => {
        let scroll = 0;
        const editor = {
            getModel: () => ({ getPositionAt: (o: number) => ({ lineNumber: 1, column: o + 1 }) }),
            getDomNode: () => ({ getBoundingClientRect: () => ({ left: 100, top: 50, bottom: 450 }) }),
            getScrolledVisiblePosition: (p: { column: number }) => ({ left: p.column * 7, top: 20 - scroll, height: 18 }),
        };
        const at = editorDraftAnchor(editor as never, 2, 6);
        expect(at()).toEqual({ left: 121, top: 70, bottom: 88 });
        scroll = 200;
        expect(at()).toBeNull();
    });

    it("starts comments and suggestions with an anchor from the editor's menu and from a PDF selection", () => {
        expect(layer).toContain("POPOVER_DRAFTS.includes(kind) ? { at: editorDraftAnchor(args.editor, from, to) } : {}");
        expect(pane).toContain("anchor: selectionAnchor");
    });

    it("draws the popover only for drafts with an anchor, and the panel only the others", () => {
        expect(popover).toContain("store.draft?.at ? store.draft : null");
        expect(popover).toContain("z-(--z-popover)");
        expect(panel).toContain("store.draft && !store.draft.at ? store.draft : null");
    });
});
