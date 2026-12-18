/**
 * Whether the on-screen keyboard is (about to be) up (ADR 7 §1: the tab bar hides then): a text field
 * has the focus. On a phone that is when the keyboard shows; there is no reliable event for the
 * keyboard itself across browsers. It counts as closed only a moment after the field lost the focus:
 * the tap that took the focus away (a send button below the field) must land before the bar comes
 * back and moves what is under the finger.
 */
import { ref, type Ref } from "vue";
import { useEventListener } from "@vueuse/core";
import { isEditable } from "@/components/common/find/keyboardOwner";

/** How long after a blur the keyboard still counts as open. */
export const KEYBOARD_SETTLE_MS = 300;

export function useKeyboardOpen(): Ref<boolean> {
    const open = ref(isEditable(document.activeElement));
    const check = () => (open.value = isEditable(document.activeElement));
    useEventListener(document, "focusin", check);
    // After a blur the focus may move on to another field: look once it has landed and the tap is done.
    useEventListener(document, "focusout", () => void setTimeout(check, KEYBOARD_SETTLE_MS));
    return open;
}
