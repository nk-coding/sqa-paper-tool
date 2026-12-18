/**
 * Phone or not (ADR 7 §1, docs/develop/architecture.md "Mobile shell"): one `matchMedia` for the whole
 * app decides between the desktop shell (rails, side panels, editor) and the mobile shell
 * (`components/mobile/`, a bottom tab bar). Below 768 px is a phone; tablets and small laptops keep the
 * desktop shell. Routes, stores and deep links are the same in both; only the shell differs.
 *
 * While it is a phone the document root carries the class `phone`: the `phone:` variant (index.css)
 * and the touch-target rule hang on it, so surfaces portalled to the body (sheets, menus) follow too.
 */
import { readonly, ref, type Ref } from "vue";

/** The widest phone, in CSS px (767.98: the 768 px tablet is not one, sub-pixel zoom included). */
export const PHONE_MAX_WIDTH = 767.98;
export const PHONE_QUERY = `(max-width: ${PHONE_MAX_WIDTH}px)`;
/** The class on `<html>` while the mobile shell is in use. */
export const PHONE_CLASS = "phone";

let phone: Ref<boolean> | null = null;
let stop: (() => void) | null = null;

function apply(on: boolean): void {
    if (phone) phone.value = on;
    if (typeof document !== "undefined") document.documentElement.classList.toggle(PHONE_CLASS, on);
}

function start(): Ref<boolean> {
    const mq = typeof window !== "undefined" && typeof window.matchMedia === "function" ? window.matchMedia(PHONE_QUERY) : null;
    phone = ref(false);
    apply(!!mq?.matches);
    if (mq) {
        const onChange = (e: MediaQueryListEvent) => apply(e.matches);
        mq.addEventListener("change", onChange);
        stop = () => mq.removeEventListener("change", onChange);
    }
    return phone;
}

/** Whether the app runs in the mobile shell (reactive; the same ref everywhere). */
export function useViewport(): { phone: Readonly<Ref<boolean>> } {
    return { phone: readonly(phone ?? start()) };
}

/** Tests: forget the media query, so the next `useViewport()` asks again. */
export function resetViewport(): void {
    stop?.();
    stop = null;
    phone = null;
    if (typeof document !== "undefined") document.documentElement.classList.remove(PHONE_CLASS);
}
