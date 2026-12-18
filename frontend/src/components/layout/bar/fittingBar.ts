import { computed, inject, onBeforeUnmount, onMounted, provide, ref, shallowReactive, useId, watch, type ComputedRef, type InjectionKey, type Ref, type VNode } from "vue";
import { useEventListener } from "@vueuse/core";
import { barSteps, nextLevel, statesAt, type BarItemSpec, type BarItemState } from "@/lib/barFit";

/**
 * A top bar (or panel header) that stays one line at any width (docs/develop/architecture.md, "Bars
 * that fit"): the bar measures how wide its content wants to be and how much room it has, and
 * `lib/barFit.ts` decides which `BarItem`s go compact or into the "…" menu (`BarMore`).
 *
 * Measuring: the content's natural width is the sum of the bar's direct children (plus the gaps),
 * where a child marked `data-bar-min` counts with that minimum, or its whole text when that is shorter
 * (a title that truncates), and a child
 * marked `data-bar-group` counts with its own children (a nested row that may shrink). The room is the
 * bar's content box: `clientWidth` minus padding, so the transparent borders `v-titlebar-inset` adds
 * at the ends (window controls of the installed app) are room the bar does not have.
 */

type MenuRender = () => VNode[];

interface Entry {
    spec: () => Omit<BarItemSpec, "id">;
    menu: () => MenuRender | undefined;
}

export interface FittingBar {
    state(id: string): BarItemState;
    register(id: string, entry: Entry): void;
    unregister(id: string): void;
    /** The hidden items that have a menu form, in bar order. */
    overflow: ComputedRef<{ id: string; menu: MenuRender }[]>;
}

const BAR: InjectionKey<FittingBar> = Symbol("fitting-bar");

function px(v: string): number {
    return Number.parseFloat(v) || 0;
}

/** How wide a truncating item's text would be: the widest scroll width in it. */
function fullWidth(el: HTMLElement): number {
    let w = el.scrollWidth;
    el.querySelectorAll<HTMLElement>("*").forEach((d) => (w = Math.max(w, d.scrollWidth)));
    return w;
}

/** How wide `el`'s children want to be in a row (see above). */
export function naturalWidth(el: Element): number {
    const kids = [...el.children].filter((c): c is HTMLElement => c instanceof HTMLElement && getComputedStyle(c).display !== "none" && getComputedStyle(c).position !== "absolute");
    const sum = kids.reduce((s, c) => {
        if (c.dataset.barMin !== undefined) return s + Math.min(px(c.dataset.barMin), fullWidth(c));
        if (c.dataset.barGroup !== undefined) return s + naturalWidth(c);
        return s + c.getBoundingClientRect().width;
    }, 0);
    return sum + px(getComputedStyle(el).columnGap) * Math.max(0, kids.length - 1);
}

/** The width the bar's content may take: its content box (borders and padding excluded). */
export function roomOf(el: HTMLElement): number {
    const s = getComputedStyle(el);
    return el.clientWidth - px(s.paddingLeft) - px(s.paddingRight);
}

/** Measure `el` once per frame whenever it, its items or their states change size or content. */
function watchBar(el: Ref<HTMLElement | null>, measure: () => void, states: ComputedRef<unknown>) {
    let frame = 0;
    const schedule = () => {
        if (!frame) frame = requestAnimationFrame(() => ((frame = 0), measure()));
    };
    const resizes = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(schedule);
    const observeKids = () => {
        if (!resizes || !el.value) return;
        resizes.disconnect();
        resizes.observe(el.value);
        el.value.querySelectorAll(":scope > *, :scope > [data-bar-group] > *").forEach((c) => resizes.observe(c));
        schedule();
    };
    const mutations = typeof MutationObserver === "undefined" ? null : new MutationObserver(observeKids);
    onMounted(() => {
        if (el.value) mutations?.observe(el.value, { childList: true, subtree: true, characterData: true });
        observeKids();
    });
    watch(states, schedule, { flush: "post" });
    useEventListener(window, "resize", schedule, { passive: true });
    onBeforeUnmount(() => {
        cancelAnimationFrame(frame);
        resizes?.disconnect();
        mutations?.disconnect();
    });
}

/** Make `el` a fitting bar for the `BarItem`s below it (provide). */
export function useFittingBar(el: Ref<HTMLElement | null>): FittingBar {
    const entries = shallowReactive(new Map<string, Entry>());
    const level = ref(0);
    let saved: (number | undefined)[] = [];
    let pending: { level: number; before: number } | null = null;
    const specs = computed<BarItemSpec[]>(() => [...entries].map(([id, e]) => ({ id, ...e.spec() })));
    const steps = computed(() => barSteps(specs.value));
    const states = computed(() => statesAt(specs.value, level.value));
    // The steps changed (an item came or went): what they saved is no longer known.
    watch(() => steps.value.map((s) => `${s.id}:${s.to}`).join(), () => (saved = []));

    function measure() {
        const bar = el.value;
        if (!bar || !bar.isConnected) return;
        const need = naturalWidth(bar);
        if (pending && pending.level === level.value) saved[level.value - 1] = Math.max(0, pending.before - need);
        pending = null;
        const next = nextLevel(level.value, steps.value.length, need, roomOf(bar), saved);
        if (next > level.value) pending = { level: next, before: need };
        level.value = next;
    }
    watchBar(el, measure, states);
    const bar: FittingBar = {
        state: (id) => states.value[id] ?? "full",
        register: (id, entry) => void entries.set(id, entry),
        unregister: (id) => void entries.delete(id),
        overflow: computed(() =>
            [...entries].flatMap(([id, e]) => {
                const menu = e.menu();
                return states.value[id] === "hidden" && menu ? [{ id, menu }] : [];
            }),
        ),
    };
    provide(BAR, bar);
    return bar;
}

/** The bar a `BarItem` sits in (null outside one: the item always shows in full). */
export function injectBar(): FittingBar | null {
    return inject(BAR, null);
}

/** Register an item with its bar; its state (always "full" outside a fitting bar). */
export function useBarItem(spec: Entry["spec"], menu: Entry["menu"]): ComputedRef<BarItemState> {
    const bar = injectBar();
    const id = useId();
    if (bar) {
        bar.register(id, { spec, menu });
        onBeforeUnmount(() => bar.unregister(id));
    }
    return computed(() => bar?.state(id) ?? "full");
}
