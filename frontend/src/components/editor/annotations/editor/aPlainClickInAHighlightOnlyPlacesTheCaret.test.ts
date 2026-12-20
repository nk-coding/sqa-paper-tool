// Guard: clicking into highlighted text to edit it must not open the review margin. A plain click
// only places the caret; Ctrl/Cmd+click, the gutter dot (and the hover card's link) open the item.
// While the margin is open, the item under the caret of the focused editor marks its card
// (`caretItem`) without focusing it, so nothing in the margin moves.
import { beforeEach, describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import type { ContributionArgs } from "@/components/editor/monaco/types";
import { reviewMargin } from "@/lib/annotations/margin";
import type { Placed } from "@/lib/annotations/ranges";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { caretItem, caretTracker } from "./hover";
import { clickHandler } from "./layer";

const T = { CONTENT_TEXT: 6, GUTTER_GLYPH_MARGIN: 2, GUTTER_LINE_DECORATIONS: 4 };
const PLACED: Placed[] = [{ kind: "thread", id: "t1", from: 3, to: 9 }];
type Handler = (e: unknown) => void;

function harness() {
    const on: Record<string, Handler> = {};
    let focused = true;
    let position = { lineNumber: 1, column: 1 };
    const listen = (name: string) => (fn: Handler) => ((on[name] = fn), { dispose() {} });
    const editor = {
        onMouseDown: listen("mouse"), onDidChangeCursorPosition: listen("cursor"),
        onDidFocusEditorText: listen("focus"), onDidBlurEditorText: listen("blur"),
        hasTextFocus: () => focused, getPosition: () => position,
    };
    const model = {
        getOffsetAt: (p: { column: number }) => p.column - 1,
        getPositionAt: () => ({ lineNumber: 1, column: 1 }),
    };
    const args = { monaco: { editor: { MouseTargetType: T } }, editor, model } as unknown as ContributionArgs;
    const store = useAnnotationsStore();
    clickHandler(args, store, { canDecide: () => true, decide: () => undefined }, () => PLACED);
    caretTracker(args, () => PLACED);
    const click = (type: number, mods: { ctrlKey?: boolean; metaKey?: boolean } = {}) =>
        on.mouse({ target: { type, position: { lineNumber: 1, column: 5 }, element: null }, event: { leftButton: true, ...mods } });
    const caret = (column: number) => {
        position = { lineNumber: 1, column };
        on.cursor({});
    };
    const blur = () => ((focused = false), on.blur({}));
    return { store, click, caret, blur };
}

describe("a plain click in a highlight only places the caret", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        reviewMargin.setOpen(false);
        caretItem.value = null;
    });

    it("opens nothing on a plain click in the text", () => {
        const { store, click } = harness();
        click(T.CONTENT_TEXT);
        expect(store.focus).toBeNull();
        expect(reviewMargin.open).toBe(false);
    });

    it("opens the item on Ctrl+click or Cmd+click", () => {
        for (const mods of [{ ctrlKey: true }, { metaKey: true }]) {
            setActivePinia(createPinia());
            reviewMargin.setOpen(false);
            const { store, click } = harness();
            click(T.CONTENT_TEXT, mods);
            expect(store.focus?.id).toBe("t1");
            expect(reviewMargin.open).toBe(true);
        }
    });

    it("still opens the item from its gutter dot", () => {
        const { store, click } = harness();
        click(T.GUTTER_LINE_DECORATIONS);
        expect(store.focus?.id).toBe("t1");
    });

    it("marks the card under the caret only while the margin is open, without focusing it", () => {
        const { store, caret, blur } = harness();
        caret(5);
        expect(caretItem.value).toBeNull();
        reviewMargin.setOpen(true);
        caret(5);
        expect(caretItem.value).toBe("t1");
        expect(store.focus).toBeNull();
        caret(12);
        expect(caretItem.value).toBeNull();
        caret(5);
        blur();
        expect(caretItem.value).toBeNull();
    });
});
