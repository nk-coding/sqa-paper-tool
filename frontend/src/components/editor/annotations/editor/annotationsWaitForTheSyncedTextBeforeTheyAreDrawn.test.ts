// Guard: an editor opens on an empty model and its file's text arrives over the websocket a moment
// later, as one insert. Annotations placed before that clamp to offset 0, and the insert stretched
// them over the whole file (a gutter dot on every line, the margin card at the last line) until the
// next re-read. The layer therefore places nothing, and the margin lays out no card, until the
// text has synced; then every kind sits on its own text. Line markers never grow with inserts.
import { beforeEach, describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { ref } from "vue";
import * as Y from "yjs";
import type * as Monaco from "monaco-editor";
import type { ContributionArgs } from "@/components/editor/monaco/types";
import { encodeRel } from "@/lib/collab/relpos";
import { useAnnotationsStore } from "@/lib/annotations/store";
import type { Anchor, Claim, Suggestion, Thread } from "@/lib/annotations/types";
import { layerDecorations, type LayerConstants } from "./decorations";
import { annotationLayer } from "./layer";

const TEXT = "\\section{Approach}\nWe break ties by test length.\nThe pipeline compiles tests.\nWe keep the passing ones.\n";
const NEVER_GROWS = 1;
const flush = () => new Promise((r) => setTimeout(r, 0));
const disposable = () => ({ dispose() {} });

/** A text model as Monaco's, enough for the layer: offsets, positions, content events. */
function fakeModel() {
    let text = "";
    const listeners: (() => void)[] = [];
    const positionAt = (o: number) => {
        const lines = text.slice(0, Math.max(0, Math.min(o, text.length))).split("\n");
        return { lineNumber: lines.length, column: lines[lines.length - 1].length + 1 };
    };
    const offsetAt = (p: { lineNumber: number; column: number }) =>
        text.split("\n").slice(0, p.lineNumber - 1).reduce((n, l) => n + l.length + 1, 0) + p.column - 1;
    const model = {
        getValueLength: () => text.length,
        getPositionAt: positionAt,
        getOffsetAt: offsetAt,
        isDisposed: () => false,
        onDidChangeContent: (fn: () => void) => (listeners.push(fn), disposable()),
    };
    /** What y-monaco does when the synced text reaches the Y.Text: one insert into the model. */
    const receive = (t: string) => {
        text = t;
        listeners.forEach((fn) => fn());
    };
    return { model, receive };
}

/** Every decoration set the layer draws (the last one is what the editor shows). */
function fakeEditor() {
    const drawn: Monaco.editor.IModelDeltaDecoration[][] = [];
    const editor = {
        createDecorationsCollection: () => ({
            set: (d: Monaco.editor.IModelDeltaDecoration[]) => void drawn.push(d),
            getRanges: () => (drawn.at(-1) ?? []).map((d) => ({
                getStartPosition: () => ({ lineNumber: d.range.startLineNumber, column: d.range.startColumn }),
                getEndPosition: () => ({ lineNumber: d.range.endLineNumber, column: d.range.endColumn }),
            })),
            clear: () => void drawn.push([]),
        }),
        onMouseDown: disposable, onMouseMove: disposable, onMouseLeave: disposable,
        onDidChangeCursorPosition: disposable, onDidFocusEditorText: disposable, onDidBlurEditorText: disposable,
    };
    return { editor, drawn };
}

const monaco = {
    editor: { TrackedRangeStickiness: { NeverGrowsWhenTypingAtEdges: NEVER_GROWS }, InjectedTextCursorStops: { None: 3 }, MouseTargetType: {} },
};

/** The server's document and one anchor per kind, on the text of `quote`, with sticky positions. */
function serverDoc() {
    const doc = new Y.Doc();
    const ytext = doc.getText("content");
    ytext.insert(0, TEXT);
    const anchor = (quote: string): Anchor => {
        const start = TEXT.indexOf(quote);
        const end = start + quote.length;
        return {
            id: `a-${quote}`, file_id: "f1", path: "approach.tex", start, end, quote, state: "ok", confidence: 1,
            rel_start: encodeRel(ytext, start, 0), rel_end: encodeRel(ytext, end, -1),
        };
    };
    return { doc, anchor };
}

function openEditor(store: ReturnType<typeof useAnnotationsStore>) {
    const client = new Y.Doc();
    const { model, receive } = fakeModel();
    const { editor, drawn } = fakeEditor();
    let resolve!: () => void;
    const synced = new Promise<void>((r) => (resolve = r));
    const args = {
        monaco, editor, model, ytext: client.getText("content"), synced, readOnly: false,
        file: { id: "f1", path: "approach.tex" }, ctx: { role: ref("editor") },
    } as unknown as ContributionArgs;
    const layer = annotationLayer(args, store, { canDecide: () => true, decide: () => undefined });
    /** The websocket's sync step 2: the Y.Text, then the model (y-monaco), then `synced`. */
    const sync = (server: Y.Doc) => {
        Y.applyUpdate(client, Y.encodeStateAsUpdate(server));
        receive(client.getText("content").toString());
        resolve();
    };
    return { layer, drawn, sync };
}

const lineOf = (quote: string) => TEXT.slice(0, TEXT.indexOf(quote)).split("\n").length;

describe("annotations wait for the synced text before they are drawn", () => {
    beforeEach(() => setActivePinia(createPinia()));

    function withData() {
        const server = serverDoc();
        const store = useAnnotationsStore();
        store.threads = [{ id: "t1", anchor: server.anchor("break ties"), resolved_at: null, comments: [] } as unknown as Thread];
        store.claims = [{ id: "c1", anchor: server.anchor("compiles tests"), status: "supported" } as unknown as Claim];
        store.remote = [{ id: "s1", anchor: server.anchor("passing"), status: "pending", replacement: "green" } as unknown as Suggestion];
        return { server, store };
    }

    it("draws and publishes nothing while the model is still empty", async () => {
        const { store } = withData();
        const { drawn } = openEditor(store);
        await flush();
        expect(drawn.flat()).toEqual([]);
        expect(store.placedIn("f1")).toBe(false);
        expect(store.liveRange("t1")).toBeNull();
    });

    it("places every kind on its own text once the text has synced", async () => {
        const { server, store } = withData();
        const { drawn, sync } = openEditor(store);
        await flush();
        sync(server.doc);
        await flush();
        expect(store.placedIn("f1")).toBe(true);
        for (const [id, quote] of [["t1", "break ties"], ["c1", "compiles tests"], ["s1", "passing"]]) {
            const from = TEXT.indexOf(quote);
            expect(store.liveRange(id)).toEqual({ from, to: from + quote.length });
        }
        const shown = drawn.at(-1)!;
        const dots = shown.filter((d) => d.options.linesDecorationsClassName).map((d) => d.range.startLineNumber);
        expect(dots).toEqual([lineOf("break ties"), lineOf("compiles tests"), lineOf("passing")]);
        const marks = shown.filter((d) => d.options.glyphMarginClassName).map((d) => d.range.startLineNumber);
        expect(marks).toEqual([lineOf("compiles tests")]);
        expect(shown.find((d) => d.options.inlineClassName?.includes("annot-comment"))?.range).toMatchObject({ startLineNumber: 2, endLineNumber: 2 });
    });

    it("forgets that the file is placed when its editor closes", async () => {
        const { server, store } = withData();
        const { layer, sync } = openEditor(store);
        sync(server.doc);
        await flush();
        expect(store.placedIn("f1")).toBe(true);
        layer.forEach((d) => d.dispose());
        expect(store.placedIn("f1")).toBe(false);
    });

    it("gives gutter dots and review marks ranges that never grow with text inserted at them", () => {
        const K = { stickiness: NEVER_GROWS, noCursorStop: 3 } as unknown as LayerConstants;
        const placed = [{ kind: "claim" as const, id: "c1", from: 0, to: 4 }];
        const { decorations } = layerDecorations(placed, null, false, () => ({ lineNumber: 1, column: 1 }), K);
        const lineMarks = decorations.filter((d) => d.options.linesDecorationsClassName || d.options.glyphMarginClassName);
        expect(lineMarks).toHaveLength(2);
        for (const d of lineMarks) expect(d.options.stickiness).toBe(NEVER_GROWS);
    });
});
