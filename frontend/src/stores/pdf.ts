/**
 * Reader state shared between the PDF viewer and the panels that point into it
 * (structure panel, later the chat's citation pills).
 *
 * - `currentPage` — page on screen per document key (the paper id).
 * - `focus` — the last "open here" request. The viewer of `focus.kind` jumps to
 *   the page and highlights the item's locator `rects` (PDF points, top-left
 *   origin) or, without rects, the loosely matched `quote` / `matches` terms.
 *   `nonce` changes on every call, so clicking the same row twice re-triggers.
 */
import { defineStore } from "pinia";
import { reactive, ref } from "vue";

export interface PdfFocus {
    kind: string;
    page: number;
    quote?: string;
    matches?: string[];
    rects?: number[][];
    nonce: number;
}

export const usePdfStore = defineStore("pdf", () => {
    const currentPage = reactive<Record<string, number>>({});
    const focus = ref<PdfFocus | null>(null);
    let nonce = 0;

    function openAt(
        kind: string,
        page: number,
        opts: { quote?: string; matches?: string[]; rects?: number[][] } = {},
    ): void {
        const p = Number.isFinite(page) && page >= 1 ? Math.floor(page) : 1;
        currentPage[kind] = p;
        focus.value = {
            kind,
            page: p,
            quote: opts.quote?.trim() ? opts.quote : undefined,
            matches: opts.matches?.filter((m) => m.trim()) ?? undefined,
            rects: opts.rects?.length ? opts.rects : undefined,
            nonce: ++nonce,
        };
    }

    function setCurrentPage(kind: string, page: number): void {
        if (page >= 1) currentPage[kind] = page;
    }

    function clearFocus(kind?: string): void {
        if (!kind || focus.value?.kind === kind) focus.value = null;
    }

    return { currentPage, focus, openAt, setCurrentPage, clearFocus };
});
