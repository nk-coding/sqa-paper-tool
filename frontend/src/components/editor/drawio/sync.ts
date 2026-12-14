/**
 * Keeps a draw.io frame and the file's shared Y.Text in step (docs/develop/drawio.md, "Saving and
 * collaboration"):
 *
 * - **Frame → text**: every save of the editor (it saves on each change) becomes one edit of the
 *   changed lines below the header (`diagramEdit`), in a transaction of this origin. So the file is
 *   stored by the ordinary live-document path, and concurrent edits to other shapes (another
 *   person, an agent, the XML view) merge line by line in Yjs.
 * - **Text → frame**: a change from anywhere else is handed to the editor a moment later as a
 *   `merge`, draw.io's own three-way merge of a newer file into the open diagram, which keeps the
 *   selection, view and undo history. Only XML that parses is handed over; a broken file (say, a
 *   half-typed tag in the XML view) leaves the diagram at the last good state, flagged, until the
 *   text parses again or the next save from the diagram replaces the broken lines.
 */
import type * as Y from "yjs";
import { diagramEdit, normalizeDrawioXml, splitHeader } from "@/lib/diagrams/drawio";

/** The transaction origin of the frame's saves (the export's auto-run sees them as local edits). */
export const DRAWIO_ORIGIN = "drawio";

const MERGE_DELAY_MS = 300;

export interface SyncedFrame {
    load(xml: string): void;
    merge(xml: string): void;
}

export interface SyncOptions {
    readOnly(): boolean;
    /** Whether `xml` is well-formed (DOMParser in the browser). */
    parses(xml: string): boolean;
    /** The text stopped (or started again) being well-formed XML. */
    invalid?(broken: boolean): void;
}

export class DrawioSync {
    /** The diagram (normalised body) the frame shows as far as we know. */
    private shown: string | null = null;
    private timer: ReturnType<typeof setTimeout> | undefined;
    private readonly observer = (_: unknown, tr: Y.Transaction) => {
        if (tr.origin === DRAWIO_ORIGIN) return;
        clearTimeout(this.timer);
        this.timer = setTimeout(() => this.push(), MERGE_DELAY_MS);
    };

    private readonly ytext: Y.Text;
    private readonly frame: SyncedFrame;
    private readonly opts: SyncOptions;

    constructor(ytext: Y.Text, frame: SyncedFrame, opts: SyncOptions) {
        this.ytext = ytext;
        this.frame = frame;
        this.opts = opts;
        ytext.observe(this.observer);
    }

    /** The frame is ready: show the file as it is now. */
    loadInto(): void {
        const source = this.ytext.toString();
        this.shown = normalizeDrawioXml(splitHeader(source).body);
        this.flag(source);
        this.frame.load(source);
    }

    /** The frame saved `xml`: write what changed into the text. */
    saved(xml: string): void {
        if (this.opts.readOnly() || this.shown === null) return;
        this.shown = normalizeDrawioXml(xml);
        const edit = diagramEdit(this.ytext.toString(), xml);
        if (!edit) return;
        this.ytext.doc!.transact(() => {
            if (edit.to > edit.from) this.ytext.delete(edit.from, edit.to - edit.from);
            if (edit.text) this.ytext.insert(edit.from, edit.text);
        }, DRAWIO_ORIGIN);
        this.opts.invalid?.(false);
    }

    /** The text changed elsewhere: merge it into the frame if it is new to the frame and parses. */
    private push(): void {
        if (this.shown === null) return;
        const source = this.ytext.toString();
        const body = normalizeDrawioXml(splitHeader(source).body);
        if (!this.flag(source) || body === this.shown) return;
        this.shown = body;
        this.frame.merge(source);
    }

    /** An empty file is a new diagram, not a broken one. */
    private flag(source: string): boolean {
        const ok = splitHeader(source).body.trim() === "" || this.opts.parses(source);
        this.opts.invalid?.(!ok);
        return ok;
    }

    dispose(): void {
        clearTimeout(this.timer);
        this.ytext.unobserve(this.observer);
    }
}

/** Well-formed XML with an `<mxfile>` (or a bare `<mxGraphModel>`) root, by the browser's parser. */
export function parsesAsDiagram(source: string): boolean {
    const doc = new DOMParser().parseFromString(source, "application/xml");
    if (doc.getElementsByTagName("parsererror").length) return false;
    const root = doc.documentElement?.nodeName;
    return root === "mxfile" || root === "mxGraphModel";
}
