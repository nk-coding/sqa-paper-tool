// Guard: find/replace selects its match while the keyboard is in the find widget. The selection menu
// (Comment, Link claim…, …) must not open for that selection: it sat right over the search box. It
// opens for a selection made in the text (the text has the keyboard) and closes when focus leaves.
import { describe, expect, it } from "vitest";
import type { MonacoApi } from "@/components/editor/monaco/types";
import type * as Monaco from "monaco-editor";
import { selectionMenu, type MenuRights } from "./menu";

const RIGHTS: MenuRights = { comment: true, claim: true, suggest: true, needsEvidence: true, decide: true, edit: true, ask: true };

function harness() {
    const on: Record<string, () => void> = {};
    let textFocus = false;
    let shown = 0;
    const listen = (name: string) => (fn: () => void) => ((on[name] = fn), { dispose() {} });
    const editor = {
        onDidChangeCursorSelection: listen("selection"), onDidFocusEditorText: listen("focus"), onDidBlurEditorText: listen("blur"),
        getSelection: () => ({ isEmpty: () => false, getStartPosition: () => ({ lineNumber: 1, column: 1 }) }),
        hasTextFocus: () => textFocus,
        addContentWidget: () => void shown++, removeContentWidget: () => void shown--, layoutContentWidget: () => undefined,
    } as unknown as Monaco.editor.IStandaloneCodeEditor;
    const monaco = { editor: { ContentWidgetPositionPreference: { ABOVE: 1, BELOW: 2 } } } as unknown as MonacoApi;
    selectionMenu(monaco, editor, { rights: () => RIGHTS, label: (k) => k, pick: () => undefined, ask: () => undefined });
    return {
        select: () => on.selection(),
        focusText: () => ((textFocus = true), on.focus()),
        blurText: () => ((textFocus = false), on.blur()),
        shown: () => shown > 0,
    };
}

describe("the selection menu stays away from the find widget's match", () => {
    it("does not open for a selection made while the find widget has the keyboard", () => {
        const m = harness();
        m.select();
        expect(m.shown()).toBe(false);
    });

    it("opens for a selection in the text and closes when the text loses the keyboard", () => {
        const m = harness();
        m.focusText();
        m.select();
        expect(m.shown()).toBe(true);
        m.blurText();
        expect(m.shown()).toBe(false);
    });
});
