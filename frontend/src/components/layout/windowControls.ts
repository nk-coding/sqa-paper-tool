/**
 * The installed app's window controls in our own top row (Window Controls Overlay; manifest
 * `display_override`, Chromium desktop only). The OS draws its buttons over the top strip of the
 * page: macOS's at the left, Windows' and Linux's at the right. `titlebar-area` is the free part
 * between them. CSS sizes the top row from it (`--top-row`, index.css); this module keeps the bars'
 * content clear of the buttons, wherever a bar sits (the workbench's top row is several bars, one per
 * column), and moves the rail's logo right of macOS's buttons. Without the overlay nothing changes.
 * docs/develop/architecture.md, "Installed app".
 */
import { computed, shallowRef, type Directive } from "vue";

/** The logo's cell (40 px) and the gap after it, reserved left of the bars when the logo moves. */
export const LOGO_RESERVE = 44;
/** The rail's padding left of the logo's cell. */
const RAIL_PAD = 4;

export interface TitlebarArea {
    x: number;
    width: number;
    height: number;
}

interface Overlay extends EventTarget {
    visible: boolean;
    getTitlebarAreaRect(): DOMRect;
}

const area = shallowRef<TitlebarArea | null>(null);
let started = false;

function overlay(): Overlay | null {
    return (navigator as Navigator & { windowControlsOverlay?: Overlay }).windowControlsOverlay ?? null;
}

function read(): void {
    const o = overlay();
    const r = o?.visible ? o.getTitlebarAreaRect() : null;
    area.value = r && r.width > 0 ? { x: r.x, width: r.width, height: r.height } : null;
}

function start(): void {
    if (started || typeof navigator === "undefined") return;
    started = true;
    overlay()?.addEventListener("geometrychange", read);
    read();
}

/** The free title bar area while the overlay is on, else null (reactive). */
export function useTitlebarArea() {
    start();
    return area;
}

/** How far the rail's logo moves right: past macOS's buttons, 0 elsewhere. */
export function logoShift(a: TitlebarArea | null): number {
    return a && a.x > 0 ? Math.max(0, a.x - RAIL_PAD) : 0;
}

/**
 * Room a bar keeps free at each end so its content stays off the window's buttons (and off the moved
 * logo). `bar` in viewport pixels; a bar below the title bar strip keeps none.
 */
export function titlebarInsets(
    bar: { left: number; right: number; top: number },
    a: TitlebarArea | null,
    viewportWidth: number,
): { left: number; right: number } {
    if (!a || bar.top >= a.height) return { left: 0, right: 0 };
    const leftEnd = a.x > 0 ? a.x + LOGO_RESERVE : 0;
    const rightStart = a.x + a.width < viewportWidth ? a.x + a.width : Infinity;
    return { left: Math.max(0, Math.ceil(leftEnd - bar.left)), right: Math.max(0, Math.ceil(bar.right - rightStart)) };
}

const cleanups = new WeakMap<HTMLElement, () => void>();

function apply(el: HTMLElement): void {
    // Borders, not padding: they add room inside the bar's box without touching its own padding, so
    // the box's edges (measured here) stay where they are.
    const r = el.getBoundingClientRect();
    const inset = titlebarInsets(r, area.value, window.innerWidth);
    el.style.borderLeft = inset.left ? `${inset.left}px solid transparent` : "";
    el.style.borderRight = inset.right ? `${inset.right}px solid transparent` : "";
}

/** `v-titlebar-inset` on a top bar: keeps its ends clear of the window controls. */
export const vTitlebarInset: Directive<HTMLElement> = {
    mounted(el) {
        const o = overlay();
        if (!o || typeof ResizeObserver === "undefined") return; // no overlay in this browser: nothing to keep clear
        start();
        const update = () => apply(el);
        const observer = new ResizeObserver(update);
        observer.observe(el);
        o.addEventListener("geometrychange", update);
        window.addEventListener("resize", update);
        update();
        cleanups.set(el, () => {
            observer.disconnect();
            o.removeEventListener("geometrychange", update);
            window.removeEventListener("resize", update);
        });
    },
    unmounted(el) {
        cleanups.get(el)?.();
        cleanups.delete(el);
    },
};

/** The logo's offset as a style (reactive), for RailLogo. */
export function useLogoShift() {
    const a = useTitlebarArea();
    return computed(() => (logoShift(a.value) ? { transform: `translateX(${logoShift(a.value)}px)` } : undefined));
}
