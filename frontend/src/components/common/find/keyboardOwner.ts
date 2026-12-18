import { useEventListener } from "@vueuse/core";
import type { Ref } from "vue";

/**
 * Whether the keyboard belongs to a viewer: focus is inside its root, or the last click was inside it
 * and focus sits on the page (a click on plain text focuses nothing). Ctrl+F from the chat, the editor
 * or another viewer stays theirs. Used by the PDF viewer and every find-in-page scope.
 */
export function useKeyboardOwner(root: Ref<HTMLElement | null>, active: () => boolean = () => true): () => boolean {
    let interactedInside = false;
    useEventListener(document, "pointerdown", (e: PointerEvent) => {
        interactedInside = !!root.value?.contains(e.target as Node);
    }, { capture: true, passive: true });
    return () => {
        if (!active() || !root.value) return false;
        const el = document.activeElement;
        if (el && el !== document.body && root.value.contains(el)) return true;
        return interactedInside && (!el || el === document.body);
    };
}

/** A field that takes typed letters (single-key shortcuts leave it alone). */
export function isEditable(el: Element | null): boolean {
    if (!el) return false;
    const tag = el.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (el as HTMLElement).isContentEditable;
}

/** Ctrl/Cmd+F without other modifiers. */
export const isFindKey = (e: KeyboardEvent) => (e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "f";
