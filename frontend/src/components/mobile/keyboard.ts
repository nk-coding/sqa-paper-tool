/**
 * Whether the on-screen keyboard is up (ADR 7 §1: the tab bar hides then, and only then). Browsers fire
 * no event for the keyboard itself, so two signs count, both only while a text field has the focus:
 *
 * - the user tapped into that field (a tap into a text field always brings the keyboard up), or
 * - the visual viewport shrank by a keyboard's height (`visualViewport`; the keyboard came up for a
 *   field focused by code, or it went down again while the field kept the focus: Android's back key).
 *
 * A field focused by code alone (a view that focuses its composer on open) does not count: on a phone
 * that brings no keyboard, so hiding the bar would only take the navigation away. A checkbox or button
 * takes no text and never counts. After a blur the keyboard counts as closed only a moment later: the
 * tap that took the focus away (a send button below the field) must land before the bar comes back and
 * moves what is under the finger.
 */
import { ref, type Ref } from "vue";
import { useEventListener } from "@vueuse/core";

/** How long after a blur the keyboard still counts as open. */
export const KEYBOARD_SETTLE_MS = 300;
/** A visual viewport this much lower than the window has a keyboard below it (browser bars are less). */
export const KEYBOARD_MIN_PX = 120;

const NO_TEXT = new Set(["button", "checkbox", "color", "file", "hidden", "image", "radio", "range", "reset", "submit"]);

/** A field that brings up the on-screen keyboard. */
export function takesText(el: Element | null): el is HTMLElement {
    if (!el) return false;
    if (el.tagName === "TEXTAREA") return true;
    if (el.tagName === "INPUT") return !NO_TEXT.has((el as HTMLInputElement).type);
    return (el as HTMLElement).isContentEditable;
}

/** Whether the visual viewport leaves a keyboard's height of the window uncovered (null: cannot tell). */
function viewportShowsKeyboard(): boolean | null {
    const vv = window.visualViewport;
    if (!vv) return null;
    return window.innerHeight - vv.height * vv.scale > KEYBOARD_MIN_PX;
}

export function useKeyboardOpen(): Ref<boolean> {
    const open = ref(false);
    /** The text field the last touch or click landed in. */
    let tapped: Element | null = null;
    /** The viewport showed the keyboard while the current field had the focus. */
    let seen = false;
    const check = () => {
        const el = document.activeElement;
        if (!takesText(el)) {
            seen = false;
            return void (open.value = false);
        }
        const shown = viewportShowsKeyboard();
        if (shown) seen = true;
        // Once the viewport has shown the keyboard it alone tells; before, the tap does.
        open.value = shown || (!seen && !!tapped && (tapped === el || tapped.contains(el) || el.contains(tapped)));
    };
    useEventListener(document, "pointerdown", (e: PointerEvent) => {
        const target = e.target instanceof Element ? e.target : null;
        const field = target?.closest("textarea, input, [contenteditable]") ?? null;
        tapped = takesText(field) ? field : null;
    }, { capture: true, passive: true });
    // Into a text field: at once. Anywhere else (a send button takes the focus on Android) and after a
    // blur: once the tap is done, and the focus may have moved on to another field by then.
    const settle = () => void setTimeout(check, KEYBOARD_SETTLE_MS);
    useEventListener(document, "focusin", () => (takesText(document.activeElement) ? check() : settle()));
    useEventListener(document, "focusout", settle);
    if (typeof window !== "undefined" && window.visualViewport) useEventListener(window.visualViewport, "resize", check);
    return open;
}
