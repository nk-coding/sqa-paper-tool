/**
 * What every annotation view (review margin, Claims area, references tab, toggle) needs:
 * the editor context, the shared store (attached for the view's lifetime), the user's
 * rights, revealing an annotation in its file, opening evidence in the related-work reader,
 * project events, scrolling to the focused row, a guarded runner for API calls and the
 * re-attach / confirm-position actions of items whose anchor moved. Owner: R5.
 *
 * Needs EDITOR_CTX: the project shell provides it for the editor, Related work and the Claims area.
 */
import { computed, inject, nextTick, onBeforeUnmount, ref, watch, type Ref } from "vue";
import { useRouter } from "vue-router";
import { EDITOR_CTX, type OpenOptions } from "@/components/editor/context";
import { errorText } from "@/lib/api";
import { revealRange, type AnnotKind } from "@/lib/annotations/ranges";
import { rightsOf } from "@/lib/annotations/roles";
import { useAnnotationsStore } from "@/lib/annotations/store";
import type { Anchor, SourceEvidence } from "@/lib/annotations/types";
import { sourceQuery } from "@/components/sources/context";
import { holdUntilPlaced } from "./reattachInEditor";

export function useAnnotations() {
    const ctx = inject(EDITOR_CTX);
    if (!ctx) throw new Error("annotation views need the editor context (EDITOR_CTX)");
    const store = useAnnotationsStore();
    const router = useRouter();
    onBeforeUnmount(store.attach(ctx));
    const rights = computed(() => rightsOf(ctx.role.value));
    const notice = ref<string | null>(null);
    const busy = ref<string | null>(null);

    /**
     * Focus the item and open its file at the (live) range, from anywhere in the project (the PDF
     * follows the focused item's mark); orphans open the file only. The store is held until the
     * file's editor has placed its items, so the focus survives this view unmounting first.
     */
    function reveal(kind: AnnotKind, id: string, anchor: Anchor, opts?: OpenOptions): void {
        if (anchor.file_id) holdUntilPlaced(store, ctx!, anchor.file_id);
        store.focusItem(kind, id, false);
        if (!anchor.file_id) return;
        ctx!.openFile(anchor.file_id, anchor.state === "orphaned" ? undefined : revealRange(anchor, store.liveRange(id)), opts);
    }

    /** Evidence opens in the project's related-work reader (old paper refs: the context's fallback). */
    function openEvidence(paperId: string | null | undefined, paperRef: string, itemKey: string): void {
        if (!paperId || !router) return ctx!.openPaperItem(paperRef, itemKey);
        const base = ctx!.shareToken ? `/s/${encodeURIComponent(ctx!.shareToken)}` : `/p/${encodeURIComponent(ctx!.projectId)}`;
        void router.push({ path: `${base}/related/${encodeURIComponent(paperId)}`, query: { item: itemKey } });
    }

    /** Source evidence opens in the source's viewer at its version, the span selected. */
    function openSource(ev: Pick<SourceEvidence, "source_key" | "version" | "selector">): void {
        if (!router) return;
        const base = ctx!.shareToken ? `/s/${encodeURIComponent(ctx!.shareToken)}` : `/p/${encodeURIComponent(ctx!.projectId)}`;
        void router.push({ path: `${base}/sources/${encodeURIComponent(ev.source_key)}`, query: sourceQuery({ v: ev.version, sel: ev.selector }) });
    }

    function onEvents(types: string[], fn: () => void): void {
        const offs = types.map((type) => ctx!.onEvent(type, fn));
        onBeforeUnmount(() => offs.forEach((off) => off()));
    }

    /** Run an API call with a busy marker; failures land in `notice`. */
    async function run<T>(key: string, fn: () => Promise<T>): Promise<T | undefined> {
        busy.value = key;
        notice.value = null;
        try {
            return await fn();
        } catch (err) {
            notice.value = errorText(err);
            return undefined;
        } finally {
            if (busy.value === key) busy.value = null;
        }
    }

    /** Scroll the row of the focused `kind` item into view (`data-annot-row` attribute). */
    function scrollToFocus(kind: AnnotKind, root: Ref<HTMLElement | null>): void {
        watch(() => store.focus, async (f) => {
            if (f?.kind !== kind) return;
            await nextTick();
            root.value?.querySelector(`[data-annot-row="${CSS.escape(f.id)}"]`)?.scrollIntoView({ block: "nearest" });
        });
    }

    const pathOf = (fileId: string | null) => ctx.files.value.find((f) => f.id === fileId)?.path ?? "";

    /** Row handlers for a fuzzy or orphaned anchor: pick a new passage, or confirm where it is. */
    function anchorFixes(kind: AnnotKind, id: string, anchor: Anchor) {
        return {
            reattach: () => {
                store.startReattach({ kind, id, quote: anchor.quote, path: pathOf(anchor.file_id) || anchor.path || "" });
                reveal(kind, id, anchor);
            },
            confirm: () => void run(id, () => store.confirmPosition(kind, id, anchor)),
        };
    }

    const confirmReattach = () => run("reattach", () => store.confirmReattach());

    return {
        ctx, store, rights, notice, busy, reveal, openEvidence, openSource, onEvents, run, scrollToFocus, pathOf, anchorFixes, confirmReattach,
    };
}
