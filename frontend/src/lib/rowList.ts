/**
 * The keyboard of every list of rows (VS Code's lists): ONE tab stop per list (roving
 * `tabindex`), ↑/↓ move the focus row by row, Home/End jump to the ends, Enter and Space activate
 * the row (open the paper, the claim, …), and the focused row scrolls into view.
 *
 * Driven by the DOM, so a list only marks its rows and needs no index bookkeeping:
 *  - `data-row` on each row (the element that wears the `row-focus` look, see index.css);
 *  - `data-row-main` on the row's focus target when that is not the row itself (a row whose
 *    main link sits inside it).
 * Other controls in a row (actions, a note field) stay ordinary controls: their keys are theirs,
 * and they are taken out of the tab order in every row but the current one, so Tab leaves the list
 * after the current row. The file tree has its own model (`editor/tree/treeKeys.ts`).
 */
import { onBeforeUnmount, watch } from "vue";
import { unrefElement, type MaybeComputedElementRef } from "@vueuse/core";

export const ROW_ATTR = "data-row";
export const ROW_MAIN_ATTR = "data-row-main";
/** Marks a control this list took out of the tab order; holds its own `tabindex` ("" = none). */
const PARKED_ATTR = "data-row-parked";
const FOCUSABLE = "a[href], button, input, select, textarea, [tabindex]";

/** The row's focus target: the row itself or its `data-row-main` element. */
export function rowMain(row: HTMLElement): HTMLElement {
    if (row.hasAttribute(ROW_MAIN_ATTR)) return row;
    return row.querySelector<HTMLElement>(`[${ROW_MAIN_ATTR}]`) ?? row;
}

/** The rows a key can reach, in document order (a disabled row cannot take the focus). */
export function rowsOf(root: HTMLElement): HTMLElement[] {
    return [...root.querySelectorAll<HTMLElement>(`[${ROW_ATTR}]`)].filter((r) => !(rowMain(r) as HTMLButtonElement).disabled);
}

/** Where a key moves the focus from row `at` of `count`; null for any other key. */
export function rowTarget(key: string, at: number, count: number): number | null {
    if (key === "ArrowDown") return Math.min(at + 1, count - 1);
    if (key === "ArrowUp") return Math.max(at - 1, 0);
    if (key === "Home") return 0;
    if (key === "End") return count - 1;
    return null;
}

const isCurrent = (el: Element) =>
    (el.hasAttribute("aria-current") && el.getAttribute("aria-current") !== "false") || el.getAttribute("aria-selected") === "true";

/** The row that holds the list's tab stop: the one last focused, else the active one, else the first. */
function pickCurrent(rows: HTMLElement[], last: HTMLElement | null): HTMLElement | null {
    if (last && rows.includes(last)) return last;
    return rows.find((r) => isCurrent(r) || isCurrent(rowMain(r))) ?? rows[0] ?? null;
}

/** Takes a row's other controls out of the tab order, or gives them back. */
function park(row: HTMLElement, main: HTMLElement, out: boolean): void {
    for (const el of row.querySelectorAll<HTMLElement>(FOCUSABLE)) {
        if (el === main) continue;
        const parked = el.getAttribute(PARKED_ATTR);
        if (out && parked === null) {
            el.setAttribute(PARKED_ATTR, el.getAttribute("tabindex") ?? "");
            el.tabIndex = -1;
        } else if (!out && parked !== null) {
            if (parked === "") el.removeAttribute("tabindex");
            else el.setAttribute("tabindex", parked);
            el.removeAttribute(PARKED_ATTR);
        }
    }
}

/** Gives the tab stop to `current` and takes it from every other row. */
export function syncTabStops(root: HTMLElement, last: HTMLElement | null): HTMLElement | null {
    const rows = rowsOf(root);
    const current = pickCurrent(rows, last);
    for (const row of rows) {
        const main = rowMain(row);
        main.tabIndex = row === current ? 0 : -1;
        park(row, main, row !== current);
    }
    return current;
}

export function focusRow(row: HTMLElement): void {
    rowMain(row).focus({ preventScroll: true });
    row.scrollIntoView?.({ block: "nearest" });
}

/** Wires the keyboard model onto the list element (or component, or a getter of either) behind `list`. */
export function useRowListKeys(list: MaybeComputedElementRef) {
    let last: HTMLElement | null = null;
    let root: HTMLElement | null = null;
    const sync = () => root && (last = syncTabStops(root, last));
    const observer = typeof MutationObserver === "undefined" ? null : new MutationObserver(sync);

    function onKeydown(e: KeyboardEvent): void {
        if (!root || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
        const rows = rowsOf(root);
        const at = rows.findIndex((r) => rowMain(r) === e.target);
        if (at < 0) return; // a field or an action inside a row keeps its keys
        const to = rowTarget(e.key, at, rows.length);
        if (to !== null) {
            e.preventDefault();
            focusRow(rows[to]);
        } else if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            rowMain(rows[at]).click();
        }
    }
    function onFocusin(e: FocusEvent): void {
        const row = (e.target as HTMLElement).closest<HTMLElement>(`[${ROW_ATTR}]`);
        if (!root || !row || !root.contains(row) || row === last) return;
        last = row;
        sync();
    }

    function attach(el: HTMLElement | null): void {
        root?.removeEventListener("keydown", onKeydown);
        root?.removeEventListener("focusin", onFocusin);
        observer?.disconnect();
        root = el;
        if (!el) return;
        el.addEventListener("keydown", onKeydown);
        el.addEventListener("focusin", onFocusin);
        observer?.observe(el, { childList: true, subtree: true });
        sync();
    }
    watch(() => unrefElement(list) as HTMLElement | null | undefined, (el) => attach(el ?? null), { immediate: true, flush: "post" });
    onBeforeUnmount(() => attach(null));
    return { sync };
}
