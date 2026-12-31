/**
 * Comments, claims and suggested edits from a text selection in the Verify view's manuscript PDF
 * (the "PDF" view of the sentence), as in the editor's PDF (components/editor/pdf/useSelectionDrafts.ts):
 * the selection is located in the LaTeX source the same way (`locateDraft`) and becomes the same draft,
 * anchored on the source. The editor need not be open: the file's text is the open editor's (with its
 * Yjs positions) or the server's current version (offsets). The draft's form opens in the Verify view,
 * under the sentence (`draft`), so the claim being verified stays in front of the user; the review
 * margin is not opened.
 */
import { computed, shallowRef, toRaw, type Ref } from "vue";
import type { PdfSelection } from "@/components/pdf/selection";
import { draftKinds, draftOn, locateDraft, type DraftSource } from "@/components/editor/pdf/useSelectionDrafts";
import type { MacroTexts } from "@/components/editor/pdf/selectionSource";
import type { EditorSession } from "@/components/editor/shell/session";
import { useAnnotationsStore, type Draft, type DraftKind } from "@/lib/annotations/store";
import { loadSyncTex } from "@/lib/synctex";
import { findByPath } from "@/lib/writing/tree";

/** A project file's text: the open editor's, else the server's current version. */
async function readSource(session: EditorSession, path: string): Promise<DraftSource | null> {
    const file = findByPath(session.files.value, path);
    if (!file || file.kind !== "text") return null;
    const live = session.ctx.getYText(file.id);
    if (live) return { file, text: live.toString(), ytext: live };
    const res = await fetch(session.api.rawUrl(file.id, file.updated_at), { credentials: "include" });
    return res.ok ? { file, text: await res.text(), ytext: null } : null;
}

export function useVerifyPdfDrafts(opts: {
    session: Ref<EditorSession | null>;
    synctexUrl: Ref<string | null>;
    positionsUrl: Ref<string | null>;
    /** What the project's macros print (macroTexts of its LaTeX index). */
    macros?: () => MacroTexts;
    /** A notice key when the selection cannot be placed (`editor.pdf.*`). */
    flash: (key: string) => void;
}) {
    const store = useAnnotationsStore();
    /** The draft kinds the role allows (as the editor's selection menu); none for share-link guests,
     *  who read the Claims area. */
    const kinds = computed(() => (opts.session.value?.ctx.shareToken ? [] : draftKinds(opts.session.value?.ctx.role.value)));
    const made = shallowRef<Draft | null>(null);
    /** The store's draft while it is the one made here (saving or cancelling clears it). */
    const draft = computed(() => (store.draft && made.value && toRaw(store.draft) === made.value ? store.draft : null));

    async function start(kind: DraftKind, sel: PdfSelection): Promise<boolean> {
        const session = opts.session.value;
        const url = opts.synctexUrl.value;
        if (!session || !url) return (opts.flash("editor.pdf.noSynctex"), false);
        const found = await locateDraft(kind, sel, { syncTex: () => loadSyncTex(url), positionsUrl: opts.positionsUrl.value, macros: opts.macros?.() },
            (path) => readSource(session, path));
        if (typeof found === "string") return (opts.flash(found), false);
        const d = draftOn(kind, found);
        store.startDraft(d, false);
        made.value = d;
        return true;
    }

    return { kinds, start, draft };
}
