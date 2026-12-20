/**
 * Comments, claims and suggestions on a text selection in the compiled PDF. The selection's start is
 * placed in the source (the build's positions: the sentence it begins in; else SyncTeX: its line and
 * file), the file opens beside the PDF, the selected words are found in its source (selectionSource.ts)
 * and that passage becomes the draft the review margin completes: the same draft a selection in the
 * editor makes, so the comment is anchored on the LaTeX source and follows it like any other.
 *
 * With the review rail beside the PDF (`inRail`, ADR 5 §6.2) the file opens in the background (the
 * layout stays *PDF*) and the draft card opens in the rail, level with the selection (`draftPlace`).
 * On a phone (ADR 7) `openSource` reads the file from the server instead of opening an editor, and the
 * draft opens in the review sheet.
 */
import { computed, shallowRef, toRaw, type Ref } from "vue";
import type { PdfPlace } from "@/lib/annotations/pdfPlaces";
import type { PdfSelection } from "@/components/pdf/selection";
import { guestRights, rightsOf } from "@/lib/annotations/roles";
import type { ProjectRole } from "../context";
import { useAnnotationsStore, type Draft, type DraftKind } from "@/lib/annotations/store";
import { loadPositions } from "@/lib/positions/load";
import { inverseSearch, type PdfSyncObject } from "@/lib/synctex";
import { relRange } from "../annotations/editor/rel";
import type * as Y from "yjs";
import type { EditorFile } from "@/lib/writing/types";
import type { EditorSession } from "../shell/session";
import { lineStart, locateSelection, sentenceBefore } from "./selectionSource";

const KINDS: DraftKind[] = ["comment", "claim", "suggest", "needsEvidence"];

/** The draft kinds a role may start on a selection (the selection menu's actions); `guest`: through a share link. */
export function draftKinds(role: ProjectRole | null | undefined, guest = false): DraftKind[] {
    const rights = guestRights(rightsOf(role), guest);
    return KINDS.filter((k) => rights[k]);
}
/** Half a line of text (PDF points): a selection's start is the middle of its first line. */
const HALF_LINE_PT = 5;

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
    build: { syncTex: () => Promise<PdfSyncObject>; positionsUrl: string | null },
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
    const range = locateSelection(src.text, sel.text, lineStart(src.text, guess.line) + guess.col);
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
    /** The review rail is beside the PDF: drafts open there, the source in the background. */
    inRail?: () => boolean;
}) {
    const annotations = useAnnotationsStore();
    /** The draft kinds the role allows (as the editor's selection menu). */
    const kinds = computed(() => draftKinds(opts.session.ctx.role.value, !!opts.session.ctx.shareToken));
    /** The draft made here for the rail, and where its selection began in the PDF. */
    const made = shallowRef<{ draft: object; place: PdfPlace } | null>(null);
    /** Where the rail puts the draft card: while the store's draft is the one made here. */
    const draftPlace = computed(() => {
        const m = made.value;
        return m && annotations.draft && toRaw(annotations.draft) === m.draft ? m.place : null;
    });

    async function start(kind: DraftKind, sel: PdfSelection): Promise<void> {
        const rail = !!opts.inRail?.() && !!sel.start;
        const found = await locateDraft(kind, sel, { syncTex: opts.syncTex, positionsUrl: opts.positionsUrl.value },
            (path) => opts.session.openSource(path, { background: rail }));
        if (typeof found === "string") return opts.flash(found);
        const draft = draftOn(kind, found);
        annotations.startDraft(draft);
        const at = sel.start;
        made.value = rail && at ? { draft, place: { page: at.page, top: Math.max(0, at.y - HALF_LINE_PT), x: at.x, exact: true } } : null;
        found.src.show(found.start, found.end);
    }

    /** The selection bar's pick: the bar closes, the draft starts from the selection it showed. */
    function fromSelection(kind: DraftKind, selection: () => PdfSelection | null, close: () => void): void {
        const sel = selection();
        close();
        if (sel) void start(kind, sel);
    }

    return { kinds, start, fromSelection, draftPlace };
}
