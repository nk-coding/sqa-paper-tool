/**
 * Whether the on-screen keyboard is up (ADR 7 §1: the tab bar hides then, and only then). Browsers fire
 * no event for the keyboard itself; what they all do is take its height off the screen: the visual
 * viewport shrinks (Safari, Chrome on Android), or the whole window does (browsers that resize the page
 * for the keyboard). So the keyboard counts as up while a text field has the focus AND the visible height
 * is a keyboard's height (`KEYBOARD_MIN_PX`) below the tallest this window has been at its width.
 *
 * A tap into a text field alone does not count (until 2026-12-18 it did): it brings no keyboard in a
 * desktop browser's phone emulation, with a mouse in a narrow window, or with a hardware keyboard, and
 * there the bar vanished the moment the user tapped the chat's composer. Neither does a field focused by
 * code, nor a checkbox or button (they take no text). After a blur the keyboard counts as closed only a
 * moment later: the tap that took the focus away (a send button below the field) must land before the bar
 * comes back and moves what is under the finger.
 */
import { ref, type Ref } from "vue";
import { useEventListener } from "@vueuse/core";

/** How long after a blur the keyboard still counts as open. */
export const KEYBOARD_SETTLE_MS = 300;
/** A keyboard takes at least this much height off the screen (browser bars coming and going take less). */
export const KEYBOARD_MIN_PX = 120;

const NO_TEXT = new Set(["button", "checkbox", "color", "file", "hidden", "image", "radio", "range", "reset", "submit"]);

/** A field that brings up the on-screen keyboard. */
export function takesText(el: Element | null): el is HTMLElement {
    if (!el) return false;
    if (el.tagName === "TEXTAREA") return true;
    if (el.tagName === "INPUT") return !NO_TEXT.has((el as HTMLInputElement).type);
    return (el as HTMLElement).isContentEditable === true;
}

/** The height the user sees, in layout px (a pinch zoom changes the viewport's size, not this). */
function visibleHeight(): number {
    const vv = window.visualViewport;
    return vv ? vv.height * vv.scale : window.innerHeight;
}

export function useKeyboardOpen(): Ref<boolean> {
    const open = ref(false);
    /** The tallest the window has been at `width`: the screen without a keyboard (a turn starts over). */
    let width = window.innerWidth;
    let full = 0;
    const check = () => {
        if (window.innerWidth !== width) {
            width = window.innerWidth;
            full = 0;
        }
        const seen = visibleHeight();
        full = Math.max(full, window.innerHeight, seen);
        open.value = takesText(document.activeElement) && full - seen > KEYBOARD_MIN_PX;
    };
    check();
    // Into a text field: at once (the keyboard may already be up). Anywhere else and after a blur: once
    // the tap is done.
    const settle = () => void setTimeout(check, KEYBOARD_SETTLE_MS);
    useEventListener(document, "focusin", () => (takesText(document.activeElement) ? check() : settle()));
    useEventListener(document, "focusout", settle);
    useEventListener(window, "resize", check);
    if (window.visualViewport) useEventListener(window.visualViewport, "resize", check);
    return open;
}
