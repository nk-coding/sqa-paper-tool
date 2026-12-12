/**
 * Comments, claims and suggestions on a text selection in the compiled PDF. The selection's start is
 * placed in the source (the build's positions: the sentence it begins in; else SyncTeX: its line and
 * file), the file opens beside the PDF, the selected words are found in its source (selectionSource.ts)
 * and that passage becomes the draft the review margin completes: the same draft a selection in the
 * editor makes, so the comment is anchored on the LaTeX source and follows it like any other.
 */
import { computed, type Ref } from "vue";
import type { PdfSelection } from "@/components/pdf/selection";
import { rightsOf } from "@/lib/annotations/roles";
import { useAnnotationsStore, type DraftKind } from "@/lib/annotations/store";
import { loadPositions } from "@/lib/positions/load";
import { inverseSearch, type PdfSyncObject } from "@/lib/synctex";
import { relRange } from "../annotations/editor/rel";
import type { EditorSession } from "../shell/session";
import { lineStart, locateSelection, sentenceBefore } from "./selectionSource";

const KINDS: DraftKind[] = ["comment", "claim", "suggest"];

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

export function useSelectionDrafts(opts: {
    session: Pick<EditorSession, "ctx" | "openSource">;
    syncTex: () => Promise<PdfSyncObject>;
    positionsUrl: Ref<string | null>;
    flash: (key: string) => void;
}) {
    const annotations = useAnnotationsStore();
    /** The draft kinds the role allows (as the editor's selection menu). */
    const kinds = computed(() => {
        const rights = rightsOf(opts.session.ctx.role.value);
        return KINDS.filter((k) => rights[k]);
    });

    async function start(kind: DraftKind, sel: PdfSelection): Promise<void> {
        let sync: PdfSyncObject;
        try {
            sync = await opts.syncTex();
        } catch {
            return opts.flash("editor.pdf.noSynctex");
        }
        const guess = await guessStart(sync, opts.positionsUrl.value, sel);
        const src = guess ? await opts.session.openSource(guess.path) : null;
        if (!guess || !src) return opts.flash("editor.pdf.notFound");
        if (kind === "suggest" && src.file.generated) return opts.flash("editor.pdf.generatedFile");
        const range = locateSelection(src.text, sel.text, lineStart(src.text, guess.line) + guess.col);
        if (!range) return opts.flash("editor.pdf.selectionNotFound");
        annotations.startDraft({
            kind, range: relRange(src.ytext, src.file.id, range.start, range.end), quote: src.text.slice(range.start, range.end), path: src.file.path,
        });
        src.show(range.start, range.end);
    }

    return { kinds, start };
}
