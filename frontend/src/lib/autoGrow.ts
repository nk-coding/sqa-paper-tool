/**
 * Text fields that grow with what is typed (the chat composer, the comment boxes of the review
 * margin), up to a cap, then scroll. `rows` stays the starting (and smallest) height; the field's
 * border is added, as `scrollHeight` leaves it out and the box is sized border-box.
 */
import type { Directive } from "vue";

/** Default cap in px: about ten lines of small text. */
export const AUTO_GROW_MAX = 200;

/** Fit `el` to its content, at most `max` px high. */
export function fitToContent(el: HTMLTextAreaElement, max = AUTO_GROW_MAX): void {
    el.style.height = "auto";
    const full = el.scrollHeight + el.offsetHeight - el.clientHeight;
    el.style.height = `${Math.min(full, max)}px`;
    el.style.overflowY = full > max ? "auto" : "hidden";
}

const fit = (el: HTMLTextAreaElement, max: number | undefined) => fitToContent(el, max ?? AUTO_GROW_MAX);
const listeners = new WeakMap<HTMLTextAreaElement, () => void>();

/** `v-auto-grow` (or `v-auto-grow="max"`) on a `Textarea`: fits on every input and whenever the
 *  owner re-renders (a field emptied after sending shrinks back). */
export const vAutoGrow: Directive<HTMLTextAreaElement, number | undefined> = {
    mounted(el, binding) {
        const onInput = () => fit(el, binding.value);
        listeners.set(el, onInput);
        el.addEventListener("input", onInput);
        fit(el, binding.value);
    },
    updated(el, binding) {
        fit(el, binding.value);
    },
    beforeUnmount(el) {
        const onInput = listeners.get(el);
        if (onInput) el.removeEventListener("input", onInput);
        listeners.delete(el);
    },
};
