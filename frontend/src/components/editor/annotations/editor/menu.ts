/**
 * The selection menu: select text → "Comment", "Link claim…", "Suggest edit", "Needs evidence", "Ask the agent",
 * as far as the role allows — a Monaco content widget above the selection. Picking a draft kind
 * turns the selection into a draft (range + Yjs sticky positions + quote) that the Review panel
 * completes; "Ask the agent" hands the selection to the chat dock. Either way the selection
 * collapses so the menu closes. While an annotation is being re-attached
 * (`suspended`) the menu stays closed: the selection is the new passage. It shows only while the
 * text has the keyboard (not for the match find/replace selects from its widget). Owner: M3.
 */
import type * as Monaco from "monaco-editor";
import { zVar } from "@/lib/layers";
import type { AnnotationRights } from "@/lib/annotations/roles";
import type { DraftKind } from "@/lib/annotations/store";
import type { MonacoApi } from "@/components/editor/monaco/types";

export type MenuKind = DraftKind | "ask";
/** What the menu may offer: the annotation rights plus asking the project chat (members, not guests). */
export type MenuRights = AnnotationRights & { ask: boolean };

export interface MenuHooks {
    rights(): MenuRights;
    label(kind: MenuKind): string;
    pick(kind: DraftKind, from: number, to: number, quote: string): void;
    /** Hand the current selection to the chat dock. */
    ask(): void;
    suspended?(): boolean;
}

const ENTRIES: { kind: MenuKind; right: keyof MenuRights }[] = [
    { kind: "comment", right: "comment" },
    { kind: "claim", right: "claim" },
    { kind: "suggest", right: "suggest" },
    { kind: "needsEvidence", right: "needsEvidence" },
    { kind: "ask", right: "ask" },
];

/** The menu entries the rights allow. */
export function menuKinds(rights: MenuRights): MenuKind[] {
    return ENTRIES.filter((e) => rights[e.right]).map((e) => e.kind);
}

let nextId = 0;

export function selectionMenu(monaco: MonacoApi, editor: Monaco.editor.IStandaloneCodeEditor, hooks: MenuHooks): Monaco.IDisposable[] {
    const dom = document.createElement("div");
    dom.className = "annot-menu motion-anchored";
    dom.dataset.state = "open";
    dom.dataset.side = "top";
    dom.setAttribute("role", "toolbar");
    // Overflowing the editor it would sit under what follows it in the DOM (the PDF pane).
    dom.style.zIndex = zVar("popover");
    let at: Monaco.IPosition | null = null;
    let shown = false;
    const id = `annot-menu-${++nextId}`;
    const widget: Monaco.editor.IContentWidget = {
        allowEditorOverflow: true,
        suppressMouseDown: true,
        getId: () => id,
        getDomNode: () => dom,
        getPosition: () => (at ? { position: at, preference: [monaco.editor.ContentWidgetPositionPreference.ABOVE, monaco.editor.ContentWidgetPositionPreference.BELOW] } : null),
    };

    function choose(kind: MenuKind) {
        const model = editor.getModel();
        const sel = editor.getSelection();
        if (!model || !sel || sel.isEmpty()) return;
        if (kind === "ask") hooks.ask();
        else hooks.pick(kind, model.getOffsetAt(sel.getStartPosition()), model.getOffsetAt(sel.getEndPosition()), model.getValueInRange(sel));
        // The draft (or the dock) holds the selection now: collapse it so the menu closes.
        const end = sel.getEndPosition();
        editor.setSelection(new monaco.Selection(end.lineNumber, end.column, end.lineNumber, end.column));
    }

    function render(kinds: MenuKind[]) {
        dom.replaceChildren(...kinds.map((kind) => {
            const b = document.createElement("button");
            b.type = "button";
            b.textContent = hooks.label(kind);
            b.addEventListener("click", () => choose(kind));
            return b;
        }));
    }

    function update() {
        const sel = editor.getSelection();
        // Only for a selection made in the text: find/replace selects its match while the keyboard is
        // in the find widget, and the menu would cover the search box.
        const kinds: MenuKind[] = sel && !sel.isEmpty() && editor.hasTextFocus() && !hooks.suspended?.() ? menuKinds(hooks.rights()) : [];
        at = kinds.length && sel ? sel.getStartPosition() : null;
        if (at) render(kinds);
        if (at && !shown) editor.addContentWidget(widget);
        else if (!at && shown) editor.removeContentWidget(widget);
        else if (at) editor.layoutContentWidget(widget);
        shown = !!at;
    }

    return [
        editor.onDidChangeCursorSelection(update),
        editor.onDidFocusEditorText(update),
        editor.onDidBlurEditorText(update),
        { dispose: () => shown && editor.removeContentWidget(widget) },
    ];
}
