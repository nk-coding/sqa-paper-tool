/**
 * The width of the review margin beside the editor and of the PDF review rail: one value for both,
 * dragged at their left edge (MarginResizeHandle) and remembered in localStorage across projects.
 * Clamped to MIN..MAX px; the layout also keeps it to at most 60% of the space beside it.
 */
import { ref } from "vue";
import { STORAGE_KEYS } from "@/lib/storageKeys";

export const MARGIN_WIDTH = { min: 208, max: 720, initial: 288, step: 16 } as const;

export function clampMarginWidth(px: number): number {
    return Math.round(Math.min(MARGIN_WIDTH.max, Math.max(MARGIN_WIDTH.min, px)));
}

function load(): number {
    try {
        const raw = Number(localStorage.getItem(STORAGE_KEYS.marginWidth));
        return raw ? clampMarginWidth(raw) : MARGIN_WIDTH.initial;
    } catch {
        return MARGIN_WIDTH.initial;
    }
}

export const marginWidth = ref(load());

export function setMarginWidth(px: number): void {
    marginWidth.value = clampMarginWidth(px);
    try {
        localStorage.setItem(STORAGE_KEYS.marginWidth, String(marginWidth.value));
    } catch {
        /* storage unavailable: the width lasts for the session */
    }
}

/** The CSS width of a margin column. */
export const marginWidthStyle = () => ({ width: `min(${marginWidth.value}px, 60%)` });
