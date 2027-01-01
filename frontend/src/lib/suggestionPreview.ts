/**
 * The preview PDF "with suggestions" (backend builds/preview.py): the document as it would read if every
 * pending suggestion were accepted. Its pages, SyncTeX and positions belong to the preview's text, not
 * to the live one; the pure functions here translate between the two. Offsets are those of the
 * server's anchors.
 */
import type { PdfPos } from "@/lib/positions/load";
import type { PageRects } from "@/lib/synctex";
import type { Diagnostic } from "@/lib/writing/types";
import type { Anchor } from "@/lib/annotations/types";

export interface PreviewChange {
    /** The suggestion. */
    id: string;
    anchor_id: string;
    file_id: string;
    path: string;
    /** The replaced passage of the live text … */
    start: number;
    end: number;
    replacement: string;
    /** … and where its replacement stands in the preview's text. */
    new_start: number;
    new_end: number;
}

export type SkipReason = "stale" | "overlap" | "read_only";

export interface SuggestionPreview {
    id: string;
    status: "running" | "success" | "failed" | "error" | "timeout";
    main_path: string;
    pdf_url: string | null;
    changes: PreviewChange[];
    skipped: { id: string; path: string | null; reason: SkipReason }[];
    errors: Diagnostic[];
    /** Every placed anchor in the preview's text. */
    anchors: Record<string, { file_id: string; path: string; start: number; end: number }>;
    /** The preview's text of the files it changes. */
    texts: Record<string, string>;
}

/** The offset where the 1-based `line` starts. */
function lineStart(text: string, line: number): number {
    let at = 0;
    for (let n = 1; n < line; n++) {
        const next = text.indexOf("\n", at);
        if (next < 0) return text.length;
        at = next + 1;
    }
    return at;
}

function lineAt(text: string, offset: number): number {
    let line = 1;
    for (let i = text.indexOf("\n"); i >= 0 && i < offset; i = text.indexOf("\n", i + 1)) line++;
    return line;
}

const changesOf = (p: SuggestionPreview, path: string) => p.changes.filter((c) => c.path === path);

/** A preview line of `path` in the live text (a line a suggestion adds: where that suggestion stands). */
export function liveLine(p: SuggestionPreview, path: string, line: number, liveText: string): number {
    const changes = changesOf(p, path);
    if (!changes.length) return line;
    const at = lineStart(p.texts[changes[0].file_id] ?? "", line);
    let delta = 0;
    for (const c of changes) {
        if (c.new_end <= at) delta = c.end - c.new_end;
        else if (c.new_start < at) return lineAt(liveText, c.start);
        else break;
    }
    return lineAt(liveText, at + delta);
}

/** A live line of `path` in the preview's text. */
export function previewLine(p: SuggestionPreview, path: string, line: number, liveText: string): number {
    const changes = changesOf(p, path);
    if (!changes.length) return line;
    const text = p.texts[changes[0].file_id] ?? "";
    const at = lineStart(liveText, line);
    let delta = 0;
    for (const c of changes) {
        if (c.end <= at) delta = c.new_end - c.end;
        else if (c.start < at) return lineAt(text, c.new_start);
        else break;
    }
    return lineAt(text, at + delta);
}

/** `item` with its anchor where it stands in the preview; one without a place there is orphaned. */
export function inPreview<T extends { anchor: Anchor }>(p: SuggestionPreview, item: T): T {
    const at = p.anchors[item.anchor.id];
    return { ...item, anchor: at ? { ...item.anchor, ...at, state: "ok" } : { ...item.anchor, state: "orphaned" } };
}

/** The suggestion whose replacement holds the error's line, if the error has one. */
export function culpritOf(p: SuggestionPreview, error: Pick<Diagnostic, "file" | "line">): PreviewChange | null {
    if (!error.file || !error.line) return null;
    const line = error.line;
    return changesOf(p, error.file).find((c) => {
        const text = p.texts[c.file_id] ?? "";
        return lineAt(text, c.new_start) <= line && line <= lineAt(text, c.new_end);
    }) ?? null;
}

/** The thin bar that marks where text was deleted. */
export function deletionBar(at: PdfPos): PageRects[] {
    const h = Math.max(at.h, 4);
    return [{ page: at.page, rects: [[at.x - 1.5, at.y - 0.75 * h, at.x + 1.5, at.y + 0.25 * h]] }];
}
