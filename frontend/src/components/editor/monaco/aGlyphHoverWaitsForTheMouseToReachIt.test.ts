import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type * as Monaco from "monaco-editor";
import { GLYPH_HOVER_CONTROLLER, glyphHoverGrace } from "./glyphHoverGrace";

const GLYPH = 2;
const LINE_NUMBERS = 3;
const CONTENT = 6;
const move = (type: number) => ({ target: { type } }) as unknown as Monaco.editor.IEditorMouseEvent;

function setup() {
    const card = document.createElement("div");
    const hidden = vi.fn();
    const ctl = {
        hideGlyphHover: hidden,
        _tryShowHoverWidget: (e: Monaco.editor.IEditorMouseEvent) => e.target.type === GLYPH || e.target.type === LINE_NUMBERS,
        _glyphWidget: { getDomNode: () => card },
    };
    let scroll = () => {};
    const editor = {
        getContribution: (id: string) => (id === GLYPH_HOVER_CONTROLLER ? ctl : null),
        onDidScrollChange: (fn: () => void) => ((scroll = fn), { dispose: () => (scroll = () => {}) }),
    } as unknown as Monaco.editor.ICodeEditor;
    return { ctl, card, hidden, grace: glyphHoverGrace(editor), scroll: () => scroll() };
}

describe("a glyph hover waits for the mouse to reach it", () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => vi.useRealTimers());

    it("hides only after the grace period, and not while the mouse is on the card", () => {
        const { ctl, card, hidden } = setup();
        ctl.hideGlyphHover();
        vi.advanceTimersByTime(299);
        expect(hidden).not.toHaveBeenCalled();
        vi.spyOn(card, "matches").mockReturnValue(true);
        vi.advanceTimersByTime(1);
        expect(hidden).not.toHaveBeenCalled();
        vi.spyOn(card, "matches").mockReturnValue(false);
        ctl.hideGlyphHover();
        vi.advanceTimersByTime(300);
        expect(hidden).toHaveBeenCalledOnce();
    });

    it("stays when the mouse comes back to the glyph, and line numbers are no hover target", () => {
        const { ctl, hidden } = setup();
        ctl.hideGlyphHover();
        expect(ctl._tryShowHoverWidget(move(GLYPH))).toBe(true);
        vi.advanceTimersByTime(1000);
        expect(hidden).not.toHaveBeenCalled();
        expect(ctl._tryShowHoverWidget(move(LINE_NUMBERS))).toBe(false);
        expect(ctl._tryShowHoverWidget(move(CONTENT))).toBe(false);
    });

    it("still hides at once when the text scrolls", () => {
        const { hidden, scroll } = setup();
        scroll();
        expect(hidden).toHaveBeenCalledOnce();
    });

    it("gives Monaco its own methods back, and wraps nothing it does not find", () => {
        const { ctl, hidden, grace } = setup();
        grace.dispose();
        ctl.hideGlyphHover();
        expect(hidden).toHaveBeenCalledOnce();
        const none = { getContribution: () => null, onDidScrollChange: () => ({ dispose() {} }) } as unknown as Monaco.editor.ICodeEditor;
        expect(() => glyphHoverGrace(none).dispose()).not.toThrow();
    });
});
