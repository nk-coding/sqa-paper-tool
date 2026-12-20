/**
 * What the Review panel (ADR 11) lists and how it follows the rest of the project: the scope
 * (*Document* grouped by file, or *This file*; the *PDF* layout always the document), the rows in
 * reading order, the pinned group (orphaned items; in the *PDF* layout also items the PDF does not
 * show), the chip counts, previous / next, and the watchers that keep the focused row open, listed
 * and in view (a Ctrl/Cmd+clicked highlight, a PDF mark, a deep link).
 */
import { computed, nextTick, reactive, watch, type Ref } from "vue";
import { countsFor, documentCounts, reviewMargin } from "@/lib/annotations/margin";
import { documentEntries, marginEntries, type MarginEntry } from "@/lib/annotations/marginEntries";
import { navPosition, stepEntry } from "@/lib/annotations/marginNav";
import { bindReviewScope, effectiveScope, groupByFile, inReadingOrder, pdfShows, reviewScope, setReviewScope } from "@/lib/annotations/reviewPanel";
import type { EditorSession } from "../../shell/session";
import type { useAnnotations } from "../useAnnotations";
import { useFileRanks } from "./useFileRanks";

type Annotations = ReturnType<typeof useAnnotations>;

export function useReviewPanel(a: Annotations, session: EditorSession, list: Ref<HTMLElement | null>) {
    const { store, ctx } = a;
    reviewMargin.bind(ctx.projectId);
    bindReviewScope(ctx.projectId);
    const ranks = useFileRanks(session);
    const pdfLayout = computed(() => session.shownLayout.value === "pdf");
    const scope = computed(() => effectiveScope(reviewScope.scope, pdfLayout.value));
    const activeFile = computed(() => ctx.activeFileId.value);

    const listed = computed(() => (scope.value === "file"
        ? marginEntries(store, activeFile.value, reviewMargin.filter, reviewMargin.showResolved, reviewMargin.group)
        : documentEntries(store, reviewMargin.filter, reviewMargin.showResolved, reviewMargin.group)));
    /** The rows with a place, in reading order; the pinned ones apart. */
    const sorted = computed(() => {
        const { placed, orphaned } = listed.value;
        const shows = pdfLayout.value ? pdfShows.value : null;
        const inPdf = (e: MarginEntry) => !shows || shows.has(e.key);
        return {
            rows: inReadingOrder(placed.filter(inPdf), a.pathOf, undefined, ranks.value),
            orphaned: inReadingOrder(orphaned, a.pathOf, undefined, ranks.value),
            notInPdf: inReadingOrder(placed.filter((e) => !inPdf(e)), a.pathOf, undefined, ranks.value),
        };
    });
    const groups = computed(() => (scope.value === "document" ? groupByFile(sorted.value.rows, a.pathOf) : null));
    const counts = computed(() => (scope.value === "file"
        ? countsFor(store, activeFile.value, reviewMargin.group)
        : documentCounts(store, reviewMargin.group)));
    const resolved = computed(() => store.threads.filter((th) => th.resolved_at && (scope.value === "file" ? th.anchor.file_id === activeFile.value : !!th.anchor.file_id)).length);
    const position = computed(() => navPosition(sorted.value.rows, store.focus?.id ?? null));
    const empty = computed(() => !sorted.value.rows.length && !sorted.value.orphaned.length && !sorted.value.notInPdf.length && !(store.draft && !store.draft.at));

    /** File groups folded by the reader (session only); the active file's opens again. */
    const folded = reactive(new Set<string | null>());

    /** Open an item from its row: focus it and show its passage (the *PDF* layout's PDF follows the
     *  focus by itself); the keyboard stays in the list. A click on the open row folds it. */
    function open(e: MarginEntry) {
        if (store.focus?.id === e.key && !(store.draft && !store.draft.at)) return store.clearFocus();
        reveal(e);
    }
    function reveal(e: MarginEntry) {
        const placedInPdf = pdfLayout.value && e.item.anchor.state !== "orphaned" && (!pdfShows.value || pdfShows.value.has(e.key));
        if (placedInPdf) store.focusItem(e.kind, e.key, false);
        else a.reveal(e.kind, e.key, e.item.anchor, { keepFocus: true });
    }
    function step(d: 1 | -1) {
        const e = stepEntry(sorted.value.rows, store.focus?.id ?? null, d);
        if (e) reveal(e);
    }

    function scrollTo(selector: string, block: ScrollLogicalPosition) {
        void nextTick(() => list.value?.querySelector(selector)?.scrollIntoView?.({ block }));
    }
    const findEntry = (id: string) => [...sorted.value.rows, ...sorted.value.orphaned, ...sorted.value.notInPdf].find((e) => e.key === id);

    /** An item got focus anywhere: listed (its kind shown, no group filter hiding it, its file in scope), open, in view. */
    watch(() => store.focus, (f) => {
        if (!f) return;
        reviewMargin.reveal(f.kind);
        const item = [...store.threads, ...store.claims, ...store.suggestions].find((x) => x.id === f.id);
        if (reviewMargin.group && !findEntry(f.id)) reviewMargin.group = null;
        if (item && reviewMargin.open && scope.value === "file" && item.anchor.file_id !== activeFile.value) setReviewScope("document");
        folded.delete(item?.anchor.file_id ?? null);
        scrollTo(`[data-review-item="${CSS.escape(f.id)}"]`, "nearest");
    });
    /** Another tab became active: its group opens and comes into view (unless the focused item is there). */
    watch(activeFile, (id) => {
        if (scope.value !== "document" || !reviewMargin.open) return;
        folded.delete(id);
        const focused = store.focus ? findEntry(store.focus.id) : null;
        if (focused?.item.anchor.file_id !== id && id) scrollTo(`[data-review-group="${CSS.escape(id)}"]`, "start");
    });

    return { scope, pdfLayout, activeFile, sorted, groups, counts, resolved, position, empty, folded, open, step };
}
