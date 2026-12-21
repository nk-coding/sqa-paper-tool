<script setup lang="ts">
import { onBeforeUnmount, onMounted, shallowRef } from "vue";
import { useEventListener } from "@vueuse/core";
import { layerZ, surfaceZ, thumbZ } from "@/lib/layers";
import { TRACK_PX, scrollAxes, thumbGeometry, type ThumbGeometry } from "@/lib/scrollThumb";

/**
 * The app's scrollbar for every box that is not a reka ScrollArea.
 *
 * The OS bar is hidden on every element (index.css). This one layer, mounted
 * once in App.vue, draws the ScrollArea's bar — same 10 px track, same
 * `--border` thumb, same hover fade — over whatever box scrolls under the
 * pointer: plain `overflow-auto` lists and panes,
 * popover and select lists. No call site has to opt in. Native scrolling
 * (wheel, keys, touch) is untouched; the thumb is pointer-draggable on top,
 * and a box scrolled by keyboard shows its bar while it moves.
 *
 * Fixed-position, so it never joins the box's layout or its children; clipped
 * to the box's scrolling ancestors so a bar never shows outside its box.
 * Each bar stacks at its box's level (`thumbZ`, lib/layers.ts), not above
 * everything: a page box's bar sits under every popover, tooltip and dialog,
 * a dialog's or popover's own list gets its bar just above that surface.
 */

/** reka's `scrollHideDelay`: the bar lingers this long after the pointer left. */
const HIDE_DELAY_MS = 600;
/** How long a bar stays after a keyboard or programmatic scroll. */
const FLASH_MS = 900;

interface Bar {
    el: HTMLElement;
    shown: boolean;
    /** The bar's z-index: the stacking level of the surface its box sits on. */
    z: number;
    /** The clip box (the box ∩ its clipping ancestors), viewport px. */
    clip: { left: number; top: number; width: number; height: number };
    /** The box's padding box relative to `clip`. */
    box: { left: number; top: number; width: number; height: number };
    y: ThumbGeometry | null;
    x: ThumbGeometry | null;
}

const bars = shallowRef<Bar[]>([]);
const hovered = new Set<HTMLElement>();
const lingerUntil = new Map<HTMLElement, number>();
let dragged: HTMLElement | null = null;
const keys = new WeakMap<HTMLElement, number>();
let nextKey = 0;
function keyOf(el: HTMLElement): number {
    let key = keys.get(el);
    if (key === undefined) keys.set(el, (key = nextKey++));
    return key;
}
const layer = shallowRef<HTMLElement | null>(null);

function isActive(el: HTMLElement, now: number): boolean {
    return hovered.has(el) || el === dragged || (lingerUntil.get(el) ?? 0) > now;
}

/** The part of `el` not clipped away by its ancestors, viewport px. */
function clipRect(el: HTMLElement, rect: DOMRect) {
    let { left, top, right, bottom } = rect;
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        const s = getComputedStyle(p);
        if (s.overflowX === "visible" && s.overflowY === "visible") continue;
        const r = p.getBoundingClientRect();
        left = Math.max(left, r.left);
        top = Math.max(top, r.top);
        right = Math.min(right, r.right);
        bottom = Math.min(bottom, r.bottom);
    }
    return { left, top, width: Math.max(0, right - left), height: Math.max(0, bottom - top) };
}

function measureBar(el: HTMLElement, shown: boolean): Bar | null {
    const axes = el.isConnected ? scrollAxes(el) : null;
    if (!axes) return null;
    const rect = el.getBoundingClientRect();
    const clip = clipRect(el, rect);
    if (!clip.width || !clip.height) return null;
    const box = {
        left: rect.left + el.clientLeft - clip.left,
        top: rect.top + el.clientTop - clip.top,
        width: el.clientWidth,
        height: el.clientHeight,
    };
    return {
        el,
        shown,
        z: thumbZ(surfaceZ(el), layerZ("scroll-thumb")),
        clip,
        box,
        y: axes.y ? thumbGeometry(el.clientHeight, el.scrollHeight, el.scrollTop) : null,
        x: axes.x ? thumbGeometry(el.clientWidth, el.scrollWidth, Math.abs(el.scrollLeft)) : null,
    };
}

let frame = 0;
/** Re-measure every bar on the next frame; bars that faded out are dropped. */
function schedule() {
    if (frame) return;
    frame = requestAnimationFrame(() => {
        frame = 0;
        const now = performance.now();
        const els = new Set<HTMLElement>([...bars.value.map((b) => b.el), ...hovered, ...lingerUntil.keys()]);
        if (dragged) els.add(dragged);
        const next: Bar[] = [];
        for (const el of els) {
            const active = isActive(el, now);
            if (!active) lingerUntil.delete(el);
            const prev = bars.value.find((b) => b.el === el);
            if (!active && (!prev || !prev.shown)) continue;
            const bar = measureBar(el, active);
            if (bar) next.push(bar);
        }
        bars.value = next;
        observe(next.map((b) => b.el));
    });
}

function linger(el: HTMLElement, ms: number) {
    lingerUntil.set(el, Math.max(lingerUntil.get(el) ?? 0, performance.now() + ms));
    setTimeout(schedule, ms + 20);
}

// --- What is under the pointer -------------------------------------------
function onPointerOver(event: PointerEvent) {
    const target = event.target as Node | null;
    if (target && layer.value?.contains(target)) return;
    const chain = new Set<HTMLElement>();
    for (let el = target instanceof Element ? target : null; el; el = el.parentElement) {
        if (el instanceof HTMLElement && scrollAxes(el)) chain.add(el);
    }
    for (const el of hovered) if (!chain.has(el)) linger(el, HIDE_DELAY_MS);
    hovered.clear();
    chain.forEach((el) => hovered.add(el));
    schedule();
}

function onPointerOut(event: PointerEvent) {
    if (event.relatedTarget) return;
    for (const el of hovered) linger(el, HIDE_DELAY_MS);
    hovered.clear();
    schedule();
}

function onScroll(event: Event) {
    const el = event.target;
    if (!(el instanceof HTMLElement)) return;
    if (!hovered.has(el) && el !== dragged) {
        if (!scrollAxes(el)) return;
        linger(el, FLASH_MS);
    }
    schedule();
}

// Content that grows or shrinks (a streaming answer, a folded tree) changes the
// thumb without a scroll event: watch the active boxes and their children.
const resizes = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(schedule);
let watched: HTMLElement[] = [];
function observe(els: HTMLElement[]) {
    if (!resizes || (els.length === watched.length && els.every((el, i) => el === watched[i]))) return;
    resizes.disconnect();
    watched = els;
    for (const el of els) {
        resizes.observe(el);
        Array.from(el.children).slice(0, 32).forEach((c) => resizes.observe(c));
    }
}

useEventListener(document, "pointerover", onPointerOver, { passive: true });
useEventListener(document, "pointerout", onPointerOut, { passive: true });
useEventListener(document, "scroll", onScroll, { capture: true, passive: true });
useEventListener(window, "resize", schedule, { passive: true });
onMounted(schedule);
onBeforeUnmount(() => {
    cancelAnimationFrame(frame);
    resizes?.disconnect();
});

// --- Dragging -------------------------------------------------------------
let grab = { at: 0, offset: 0 };

function onPointerDown(event: PointerEvent, bar: Bar, axis: "x" | "y") {
    if (event.button !== 0) return;
    // The bar, not a place in the content: keep focus and selection where they are.
    event.preventDefault();
    // The bar of a box in a dialog, popover or menu belongs to that surface, but stands outside it in
    // the DOM: reka would read the press as one outside (it listens on the document) and close it.
    if (bar.el.closest("[data-dismissable-layer]")) event.stopPropagation();
    (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
    dragged = bar.el;
    grab = axis === "y" ? { at: event.clientY, offset: bar.el.scrollTop } : { at: event.clientX, offset: bar.el.scrollLeft };
}

function onPointerMove(event: PointerEvent, bar: Bar, axis: "x" | "y") {
    const geo = bar[axis];
    if (dragged !== bar.el || !geo || geo.travel <= 0) return;
    const delta = ((axis === "y" ? event.clientY : event.clientX) - grab.at) / geo.travel;
    const offset = grab.offset + delta * geo.scrollable;
    if (axis === "y") bar.el.scrollTop = offset;
    else bar.el.scrollLeft = offset;
}

function onPointerUp(event: PointerEvent, bar: Bar) {
    if (dragged !== bar.el) return;
    dragged = null;
    (event.currentTarget as HTMLElement).releasePointerCapture(event.pointerId);
    linger(bar.el, HIDE_DELAY_MS);
    schedule();
}

/** The track lies over the box but is not in it: hand the wheel on to the box. */
function onWheel(event: WheelEvent, bar: Bar) {
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? bar.el.clientHeight : 1;
    bar.el.scrollBy({ left: event.deltaX * unit, top: event.deltaY * unit });
}

function trackStyle(bar: Bar, axis: "x" | "y") {
    const { box } = bar;
    const corner = bar.x && bar.y ? TRACK_PX : 0;
    return axis === "y"
        ? { left: `${box.left + box.width - TRACK_PX}px`, top: `${box.top}px`, height: `${box.height - corner}px` }
        : { left: `${box.left}px`, top: `${box.top + box.height - TRACK_PX}px`, width: `${box.width - corner}px` };
}
</script>

<template>
    <!-- No box of its own (`contents`): a fixed wrapper would be one stacking context for every bar. -->
    <div ref="layer" data-slot="scroll-thumb-layer" class="pointer-events-none contents" aria-hidden="true">
        <div
            v-for="bar in bars"
            :key="keyOf(bar.el)"
            class="fixed overflow-hidden transition-opacity"
            :class="bar.shown ? 'opacity-100' : 'opacity-0'"
            :style="{
                zIndex: bar.z,
                left: `${bar.clip.left}px`,
                top: `${bar.clip.top}px`,
                width: `${bar.clip.width}px`,
                height: `${bar.clip.height}px`,
            }"
        >
            <template v-for="axis in (['y', 'x'] as const)" :key="axis">
                <div
                    v-if="bar[axis]"
                    class="absolute flex touch-none p-px select-none"
                    :class="[
                        bar.shown ? 'pointer-events-auto' : '',
                        axis === 'y' ? 'w-2.5 border-l border-l-transparent' : 'h-2.5 flex-col border-t border-t-transparent',
                    ]"
                    :style="trackStyle(bar, axis)"
                    @pointerdown="onPointerDown($event, bar, axis)"
                    @pointermove="onPointerMove($event, bar, axis)"
                    @pointerup="onPointerUp($event, bar)"
                    @pointercancel="onPointerUp($event, bar)"
                    @wheel.passive="onWheel($event, bar)"
                >
                    <div
                        class="relative shrink-0 rounded-full bg-border"
                        :class="axis === 'y' ? 'w-full' : 'h-full'"
                        :style="
                            axis === 'y'
                                ? { height: `${bar.y!.size}px`, transform: `translateY(${bar.y!.pos}px)` }
                                : { width: `${bar.x!.size}px`, transform: `translateX(${bar.x!.pos}px)` }
                        "
                    />
                </div>
            </template>
        </div>
    </div>
</template>
