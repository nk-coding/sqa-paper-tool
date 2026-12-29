/**
 * Viewers by source kind (ADR 2 §11). Every viewer gets the same props ({@link SourceViewerProps}) and
 * emits `select` with a selector of its kind; a kind without a viewer of its own falls back to the
 * read-only plain text one, so a source of a kind the frontend does not know yet still opens. The data,
 * web, image and HTML streams register their viewers (and diffs) here with {@link registerSourceViewer}.
 */
import { defineAsyncComponent, type Component } from "vue";
import type { SourcesApi } from "@/lib/sources/api";
import type { SourceBrief } from "@/lib/sources/types";
// The viewers' shared marks (cited lines, image rectangles, table cells): loaded with the registry, so
// every viewer has them, also one that never loads Monaco (images, tables).
import "./sources.css";

export type SourceViewerMode = "view" | "pick" | "focus";

/** Props of every viewer component. */
export interface SourceViewerProps {
    api: SourcesApi;
    source: SourceBrief;
    /** The version shown (12 hex; the head unless the view asks for another). */
    version: string;
    /** Whether `version` is the head (notes are edited only there). */
    head: boolean;
    /** The selection to mark ("" = none). */
    selector: string;
    /** `view`: the source view; `pick`: compact, inside the evidence picker (selecting); `focus`: Verify's
     *  evidence pane (read-only, the span marked). */
    mode: SourceViewerMode;
    /** The viewer may change the source (a note's text): editors, on the head, in `view` mode. */
    editable: boolean;
}

/** Props of a diff component: the same source at two versions, each with its cited span. */
export interface SourceDiffProps {
    api: SourcesApi;
    source: SourceBrief;
    from: string;
    to: string;
    fromSelector?: string | null;
    toSelector?: string | null;
}

export interface SourceViewerEntry {
    /** Emits `select(selector)`; a note also `saved(SourceBrief)` after a new version. */
    viewer: Component;
    /** Compares two versions; default: the text diff. */
    diff?: Component;
}

const TextViewer = defineAsyncComponent(() => import("./viewers/TextSourceViewer.vue"));
const NoteViewer = defineAsyncComponent(() => import("./viewers/NoteSourceViewer.vue"));
const TextDiff = defineAsyncComponent(() => import("./viewers/TextSourceDiff.vue"));

/** Plain text, read-only, line selection: what a kind without a viewer of its own gets. */
export const FALLBACK_VIEWER: Required<SourceViewerEntry> = { viewer: TextViewer, diff: TextDiff };

const VIEWERS = new Map<string, SourceViewerEntry>([
    ["code", { viewer: TextViewer }],
    ["note", { viewer: NoteViewer }],
]);

export function registerSourceViewer(kind: string, entry: SourceViewerEntry): void {
    VIEWERS.set(kind, entry);
}

/** The viewer and diff of a kind (the fallback's for whatever the kind does not bring). */
export function viewerFor(kind: string): Required<SourceViewerEntry> {
    const entry = VIEWERS.get(kind);
    return { viewer: entry?.viewer ?? FALLBACK_VIEWER.viewer, diff: entry?.diff ?? FALLBACK_VIEWER.diff };
}

/** Whether a kind has a viewer of its own (else it opens as plain text). */
export function hasOwnViewer(kind: string): boolean {
    return VIEWERS.has(kind);
}

registerSourceViewer("image", { viewer: defineAsyncComponent(() => import("./viewers/ImageSourceViewer.vue")), diff: defineAsyncComponent(() => import("./viewers/ImageSourceDiff.vue")) });
registerSourceViewer("data", { viewer: defineAsyncComponent(() => import("./viewers/DataSourceViewer.vue")), diff: defineAsyncComponent(() => import("./viewers/DataSourceDiff.vue")) });
// HTML artefacts: the sandboxed frame, cited elements marked on the page; web links: the extracted text layer.
registerSourceViewer("html", { viewer: defineAsyncComponent(() => import("./viewers/HtmlArtefactViewer.vue")) });
registerSourceViewer("web", { viewer: defineAsyncComponent(() => import("./viewers/WebSourceViewer.vue")), diff: defineAsyncComponent(() => import("./viewers/WebSourceDiff.vue")) });
