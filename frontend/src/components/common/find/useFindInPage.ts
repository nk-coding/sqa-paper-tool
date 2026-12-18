import { nextTick, onBeforeUnmount, ref, watch, type Ref } from "vue";
import { useEventListener, useMutationObserver } from "@vueuse/core";
import { findAll, locate, stepMatch, type TextPiece } from "@/lib/findText";
import { scrollIntoContainer } from "@/lib/utils";
import { isFindKey, useKeyboardOwner } from "./keyboardOwner";

/** `::highlight()` names (index.css): every match, and the current one. */
export const FIND_MATCH = "find-match";
export const FIND_CURRENT = "find-current";
/** Elements whose text find skips (the find bar itself). */
export const FIND_SKIP = "data-find-skip";

/** Our ranges in the page-wide highlights; other scopes keep theirs. */
function highlights(): { all: Highlight; current: Highlight } | null {
    const reg = typeof CSS !== "undefined" ? CSS.highlights : undefined;
    if (!reg || typeof Highlight === "undefined") return null;
    for (const name of [FIND_MATCH, FIND_CURRENT]) if (!reg.has(name)) reg.set(name, new Highlight());
    return { all: reg.get(FIND_MATCH)!, current: reg.get(FIND_CURRENT)! };
}

/** The text nodes under `root` (outside skipped elements) and where each starts in their joined text. */
function textOf(root: HTMLElement): { text: string; pieces: TextPiece[] } {
    const pieces: TextPiece[] = [];
    let text = "";
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
        acceptNode: (n) => (n.parentElement?.closest(`[${FIND_SKIP}]`) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
    });
    for (let n = walker.nextNode() as Text | null; n; n = walker.nextNode() as Text | null) {
        pieces.push({ node: n, start: text.length });
        text += n.data;
    }
    return { text, pieces };
}

function rangesOf(root: HTMLElement, query: string): Range[] {
    const { text, pieces } = textOf(root);
    return findAll(text, query).flatMap((m) => {
        const a = locate(pieces, m.start);
        const b = locate(pieces, m.end, true);
        if (!a || !b) return [];
        const r = document.createRange();
        r.setStart(a.node, a.offset);
        r.setEnd(b.node, b.offset);
        return [r];
    });
}

/** Draws `ranges` (the `current`-th, 1-based, as the current one) and scrolls the current one into
 *  view; `clear` takes them away again, leaving other scopes' ranges. */
function painter() {
    return {
        paint(ranges: readonly Range[], current: number) {
            const h = highlights();
            const now = ranges[current - 1];
            if (h) {
                for (const r of ranges) h.all.add(r);
                h.current.clear();
                if (now) h.current.add(now);
            } else if (now) {
                window.getSelection()?.removeAllRanges();
                window.getSelection()?.addRange(now);
            }
            const el = now?.startContainer.parentElement;
            if (el) scrollIntoContainer(el, { block: "center" });
        },
        clear(ranges: readonly Range[]) {
            const h = highlights();
            if (h) for (const r of ranges) {
                h.all.delete(r);
                h.current.delete(r);
            }
        },
    };
}

/**
 * Find in page for a viewer that is neither Monaco nor the PDF reader (both search themselves):
 * Ctrl/Cmd+F while the viewer has the keyboard opens the bar, matches are drawn with the CSS Custom
 * Highlight API (`::highlight(find-match|find-current)`), Enter / Shift+Enter / F3 step through them
 * and the current one is scrolled into view; text that changes under an open bar is searched again.
 * Without the Highlight API the current match becomes the page's selection. docs/develop/architecture.md "Find in page".
 */
export function useFindInPage(root: Ref<HTMLElement | null>, active: () => boolean = () => true) {
    const open = ref(false);
    const query = ref("");
    const count = ref(0);
    const current = ref(0);
    const focusBar = ref(0);
    let ranges: Range[] = [];
    const owns = useKeyboardOwner(root, active);

    const draw = painter();
    const paint = () => draw.paint(ranges, current.value);
    function unpaint() {
        draw.clear(ranges);
        ranges = [];
    }

    /** Search again; `keep` keeps the position (the text changed under the bar). */
    function search(keep = false) {
        unpaint();
        ranges = open.value && root.value && query.value.trim() ? rangesOf(root.value, query.value) : [];
        count.value = ranges.length;
        current.value = ranges.length ? (keep ? Math.min(Math.max(current.value, 1), ranges.length) : 1) : 0;
        paint();
    }

    function step(d: 1 | -1) {
        current.value = stepMatch(current.value, count.value, d);
        paint();
    }

    function show() {
        open.value = true;
        focusBar.value++;
        void nextTick(() => search(true));
    }
    function close() {
        open.value = false;
        unpaint();
        count.value = current.value = 0;
        root.value?.focus({ preventScroll: true });
    }

    watch(query, () => search());
    // The viewer's text changed (loaded, re-rendered): search again. The bar's own count does not count.
    const outsideBar = (m: MutationRecord) => !(m.target instanceof Element ? m.target : m.target.parentElement)?.closest(`[${FIND_SKIP}]`);
    useMutationObserver(root, (records) => {
        if (open.value && query.value.trim() && records.some(outsideBar)) search(true);
    }, { subtree: true, childList: true, characterData: true });
    useEventListener(document, "keydown", (e: KeyboardEvent) => {
        if (e.defaultPrevented || !owns()) return;
        if (isFindKey(e)) show();
        else if (e.key === "F3" && open.value && count.value) step(e.shiftKey ? -1 : 1);
        else return;
        e.preventDefault();
    });
    onBeforeUnmount(unpaint);

    return { open, query, count, current, focusBar, show, close, next: () => step(1), prev: () => step(-1) };
}
