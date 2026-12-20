import { afterEach, describe, expect, it, vi } from "vitest";
import { applyReveal } from "../../shell/reveal";
import { fakeReviewPanel } from "./fakeReviewPanel";

/** ADR 11 §3: a row opens its item and shows its passage; the keyboard stays in the list. */
describe("clicking a review row expands it and reveals its passage in the editor, or in the PDF in the PDF layout", () => {
    let stop = () => {};
    afterEach(() => stop());
    const entry = (f: ReturnType<typeof fakeReviewPanel>, key: string) => f.panel.sorted.value.rows.find((e) => e.key === key)!;

    it("opens the file at the passage in the source layouts, keeping the keyboard in the list", () => {
        const f = fakeReviewPanel({ layout: "both", scope: "document" });
        stop = f.stop;
        f.panel.open(entry(f, "t-intro"));
        expect(f.a.reveal).toHaveBeenCalledWith("thread", "t-intro", expect.objectContaining({ file_id: "intro" }), { keepFocus: true });
        expect(f.store.focus?.id).toBe("t-intro");
    });

    it("only focuses in the PDF layout (the PDF follows the focused item's mark), and a second click folds the row", () => {
        const f = fakeReviewPanel({ layout: "pdf" });
        stop = f.stop;
        f.panel.open(entry(f, "t-main"));
        expect(f.a.reveal).not.toHaveBeenCalled();
        expect(f.store.focusItem).toHaveBeenCalledWith("thread", "t-main", false);
        f.panel.open(entry(f, "t-main"));
        expect(f.store.clearFocus).toHaveBeenCalled();
    });

    it("steps to the previous and next rows in reading order, wrapping", () => {
        const f = fakeReviewPanel({ layout: "pdf" });
        stop = f.stop;
        f.panel.step(1);
        expect(f.store.focus?.id).toBe("t-intro");
        f.panel.step(-1);
        expect(f.store.focus?.id).toBe("t-main");
    });

    it("selects the passage in the editor without taking the keyboard when asked to", () => {
        const model = { getValueLength: () => 10, getPositionAt: (o: number) => ({ lineNumber: 1, column: o + 1 }) };
        const editor = { getModel: () => model, setSelection: vi.fn(), revealRangeInCenterIfOutsideViewport: vi.fn(), focus: vi.fn() };
        applyReveal(editor as never, { from: 2, to: 4 }, false);
        expect(editor.setSelection).toHaveBeenCalled();
        expect(editor.focus).not.toHaveBeenCalled();
        applyReveal(editor as never, { from: 2, to: 4 });
        expect(editor.focus).toHaveBeenCalled();
    });
});
