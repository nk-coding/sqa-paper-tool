/**
 * Comments, claims and suggestions on a text selection in the compiled PDF. The selection's start is
 * placed in the source (the build's positions: the sentence it begins in; else SyncTeX: its line and
 * file), the file opens beside the PDF, the selected words are found in its source (selectionSource.ts)
 * and that passage becomes the draft the Review panel completes (ADR 11): the same draft a selection in
 * the editor makes, so the comment is anchored on the LaTeX source and follows it like any other.
 *
 * On the desktop (`background`) the file opens in the background, so the layout stays (in *PDF* the
 * editor opens in the collapsed source pane). On a phone (ADR 7) `openSource` reads the file from the
 * server instead of opening an editor, and the draft opens in the review sheet.
 */
import { computed, type Ref } from "vue";
import type { PdfSelection } from "@/components/pdf/selection";
import { guestRights, rightsOf } from "@/lib/annotations/roles";
import type { ProjectRole } from "../context";
import { useAnnotationsStore, type Draft, type DraftAnchor, type DraftKind } from "@/lib/annotations/store";
import { POPOVER_DRAFTS } from "../annotations/editor/draftAnchor";
import { loadPositions } from "@/lib/positions/load";
import { inverseSearch, type PdfSyncObject } from "@/lib/synctex";
import { relRange } from "../annotations/editor/rel";
import type * as Y from "yjs";
import type { EditorFile } from "@/lib/writing/types";
import type { EditorSession } from "../shell/session";
import { lineStart, locateSelection, sentenceBefore, type MacroTexts } from "./selectionSource";

const KINDS: DraftKind[] = ["comment", "claim", "suggest", "needsEvidence"];

/** The draft kinds a role may start on a selection (the selection menu's actions); `guest`: through a share link. */
export function draftKinds(role: ProjectRole | null | undefined, guest = false): DraftKind[] {
    const rights = guestRights(rightsOf(role), guest);
    return KINDS.filter((k) => rights[k]);
}

/** Where the selection starts in the source, as far as the build knows: file, and line + column. */
interface SourceGuess {
    path: string;
    line: number;
    col: number;
}

async function guessStart(sync: PdfSyncObject, positionsUrl: string | null, sel: PdfSelection): Promise<SourceGuess | null> {
    if (!sel.start) return null;
    const hit = inverseSearch(sync, sel.start.page, sel.start.x, sel.start.y);
    const positions = positionsUrl ? await loadPositions(positionsUrl) : null;
    const sentence = positions?.status === "ready" ? sentenceBefore(positions.sentences, sel.start) : null;
    // SyncTeX knows the file of the point itself; the sentence before it may still be in the file before an \input.
    const same = (a: string, b: string) => a === b || a.endsWith(`/${b}`);
    if (sentence && (!hit || same(hit.input, sentence.path))) return { path: sentence.path, line: sentence.line, col: sentence.col };
    return hit ? { path: hit.input, line: hit.line, col: 0 } : null;
}

/** A source file as a draft is placed in it: its text (and the editor's Yjs text, when it is open). */
export interface DraftSource {
    file: EditorFile;
    text: string;
    ytext: Y.Text | null;
}

/**
 * Where a PDF selection is in the source: the file `open` gives for the path the build names, and the
 * selected words found in its text; else the notice key (`editor.pdf.*`) why not. Shared by the editor's
 * PDF and the Verify view's (components/verify/useVerifyPdfDrafts.ts).
 */
export async function locateDraft<S extends DraftSource>(
    kind: DraftKind,
    sel: PdfSelection,
    build: { syncTex: () => Promise<PdfSyncObject>; positionsUrl: string | null; macros?: MacroTexts },
    open: (path: string) => Promise<S | null>,
): Promise<{ src: S; start: number; end: number } | string> {
    let sync: PdfSyncObject;
    try {
        sync = await build.syncTex();
    } catch {
        return "editor.pdf.noSynctex";
    }
    const guess = await guessStart(sync, build.positionsUrl, sel);
    const src = guess ? await open(guess.path) : null;
    if (!guess || !src) return "editor.pdf.notFound";
    if (kind === "suggest" && src.file.generated) return "editor.pdf.generatedFile";
    const range = locateSelection(src.text, sel.text, lineStart(src.text, guess.line) + guess.col,
        { before: sel.before, after: sel.after, macros: build.macros });
    return range ? { src, start: range.start, end: range.end } : "editor.pdf.selectionNotFound";
}

/** The draft of `kind` on a located passage (anchored by Yjs positions when the editor has the file). */
export function draftOn(kind: DraftKind, at: { src: DraftSource; start: number; end: number }): Draft {
    const { src, start, end } = at;
    return { kind, range: relRange(src.ytext, src.file.id, start, end), quote: src.text.slice(start, end), path: src.file.path };
}

export function useSelectionDrafts(opts: {
    session: Pick<EditorSession, "ctx" | "openSource">;
    syncTex: () => Promise<PdfSyncObject>;
    positionsUrl: Ref<string | null>;
    flash: (key: string) => void;
    /** What the project's macros print (macroTexts of its LaTeX index). */
    macros?: () => MacroTexts;
    /** Open the source in the background (the layout stays). */
    background?: boolean;
    /** Where a comment or suggestion's popover sits (the selection on screen; ADR 11 §4), read when one is
     *  picked; without one (or on a phone) the draft is finished in the Review panel or sheet. */
    anchor?: () => DraftAnchor | null;
}) {
    const annotations = useAnnotationsStore();
    /** The draft kinds the role allows (as the editor's selection menu). */
    const kinds = computed(() => draftKinds(opts.session.ctx.role.value, !!opts.session.ctx.shareToken));
    async function start(kind: DraftKind, sel: PdfSelection, at?: DraftAnchor | null): Promise<void> {
        const found = await locateDraft(kind, sel, { syncTex: opts.syncTex, positionsUrl: opts.positionsUrl.value, macros: opts.macros?.() },
            (path) => opts.session.openSource(path, { background: !!opts.background }));
        if (typeof found === "string") return opts.flash(found);
        annotations.startDraft({ ...draftOn(kind, found), ...(at ? { at } : {}) });
        found.src.show(found.start, found.end);
    }

    /** The selection bar's pick: the bar closes, the draft starts from the selection it showed. */
    function fromSelection(kind: DraftKind, selection: () => PdfSelection | null, close: () => void): void {
        const sel = selection();
        const at = POPOVER_DRAFTS.includes(kind) ? opts.anchor?.() : null;
        close();
        if (sel) void start(kind, sel, at);
    }

    return { kinds, start, fromSelection };
}
