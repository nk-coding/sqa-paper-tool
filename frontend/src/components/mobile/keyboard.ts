/**
 * Whether the on-screen keyboard is (about to be) up (ADR 7 §1: the tab bar hides then): a text field
 * has the focus. On a phone that is when the keyboard shows; there is no reliable event for the
 * keyboard itself across browsers.
 */
import { ref, type Ref } from "vue";
import { useEventListener } from "@vueuse/core";
import { isEditable } from "@/components/common/find/keyboardOwner";

export function useKeyboardOpen(): Ref<boolean> {
    const open = ref(isEditable(document.activeElement));
    const check = () => (open.value = isEditable(document.activeElement));
    useEventListener(document, "focusin", check);
    // After a blur the focus may move on to another field: look once it has landed.
    useEventListener(document, "focusout", () => void setTimeout(check, 0));
    return open;
}
