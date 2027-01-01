/**
 * The compiled manuscript as a PDF view sees it, for both shells (the desktop PdfPane and the mobile
 * shell's PDF tab, ADR 7): the shown build (the latest with a PDF) and its PDF, SyncTeX and position
 * URLs; every file's text (`useDocumentTexts`: the open editor's, else the server's); the focused
 * review item's mark (reviewMark.ts); and, while `itemsShown`, where each review item sits in the PDF
 * and the faint marks of the `listed` ones (usePdfPlaces.ts) — never without a PDF.
 *
 * With a `preview` (the PDF with the pending suggestions applied, useSuggestionPreview.ts) everything
 * here is the preview's: its PDF, SyncTeX and positions, its texts, and the items at their place in it.
 */
import { computed, type Ref } from "vue";
import { loadSyncTex } from "@/lib/synctex";
import { useAnnotationsStore } from "@/lib/annotations/store";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import type { EditorLayout } from "@/lib/writing/prefs";
import type { EditorSession } from "../shell/session";
import type { PreviewView } from "./usePreviewView";
import { projectMacroTexts } from "./projectMacroTexts";
import { useReviewMark } from "./reviewMark";
import { useDocumentTexts } from "./useDocumentTexts";
import { useItemMarks, usePdfPlaces, usePdfSources } from "./usePdfPlaces";

/** The server's text of a project file at a version (the raw route, with the share link's auth). */
export async function fetchProjectText(session: Pick<EditorSession, "api">, fileId: string, version: string | null): Promise<string> {
    const res = await fetch(session.api.rawUrl(fileId, version ?? undefined), { credentials: "include" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.text();
}

/** Every project file's text for placing items in its PDF: the open editor's, else the server's
 *  (useDocumentTexts). `session` is read on each use (Verify may set up before the shell's session). */
export function useProjectTexts(session: () => EditorSession | null) {
    return useDocumentTexts({
        // An editor that has not synced yet has an empty Y.Text: not its text (the server's is read instead).
        live: (fileId) => session()?.ctx.getYText(fileId)?.toString() || null,
        version: (fileId) => session()?.files.value.find((f) => f.id === fileId)?.updated_at ?? null,
        fetchText: (fileId, version) => {
            const s = session();
            return s ? fetchProjectText(s, fileId, version) : Promise.reject(new Error("no session"));
        },
    });
}

export function useManuscriptPdf(opts: {
    session: EditorSession;
    /** The layout the focused item's mark follows (none in the Source-only layout). */
    markLayout: Ref<EditorLayout>;
    /** The review items are placed in the PDF and marked faintly (the rail beside it, comments on). */
    itemsShown: () => boolean;
    /** The items to mark faintly. */
    listed: () => readonly MarginEntry[];
    preview?: PreviewView;
}) {
    const { session } = opts;
    const store = useAnnotationsStore();
    const { preview } = opts;
    const annotations = preview?.items ?? store;
    const previewUrl = (name: "output.pdf" | "output.synctex.gz" | "positions") =>
        preview?.shown.value ? session.api.suggestionPreviewUrl(preview.shown.value.id, name) : null;
    /** The build whose PDF is shown: the latest one that has a PDF (also while a newer one runs or failed). */
    const shown = session.builds.shown;
    const pdfUrl = computed(() => previewUrl("output.pdf") ?? (shown.value ? session.api.pdfUrl(shown.value.number) : null));
    const synctexUrl = computed(() => previewUrl("output.synctex.gz") ?? (shown.value?.synctex_url ? session.api.synctexUrl(shown.value.number) : null));
    /** The shown build's exact positions (its position build), when it has one. */
    const positionsUrl = computed(() => previewUrl("positions") ?? (shown.value?.positions ? session.api.positionsUrl(shown.value.number) : null));
    const filename = computed(() => `${session.ctx.title.value || "output"}.pdf`);

    async function syncTex() {
        if (!synctexUrl.value) throw new Error("no synctex");
        return loadSyncTex(synctexUrl.value);
    }

    const texts = useProjectTexts(() => session);
    const textOf = (fileId: string) => preview?.shown.value?.texts[fileId] ?? texts.textOf(fileId);
    const macros = () => projectMacroTexts(session);
    const reviewMark = useReviewMark({ source: annotations, layout: opts.markLayout, synctexUrl, positionsUrl, textOf, texts: texts.arrived, macros });

    const placed = () => !!pdfUrl.value && opts.itemsShown();
    const placing = { sources: usePdfSources({ positionsUrl, synctexUrl, enabled: placed }), textOf, textsArrived: texts.arrived, enabled: placed };
    const places = usePdfPlaces({ ...placing, items: annotations });
    const wordMarks = useItemMarks({ ...placing, listed: () => preview?.placed(opts.listed()) ?? opts.listed(), macros, liveRange: (id) => annotations.liveRange(id) });
    const itemMarks = computed(() => preview?.marks(wordMarks.value, placing.sources.positions.value) ?? wordMarks.value);

    return { sources: placing.sources, shown, pdfUrl, synctexUrl, positionsUrl, filename, syncTex, textOf, liveTextOf: texts.textOf, macros, reviewMark, places, itemMarks };
}
