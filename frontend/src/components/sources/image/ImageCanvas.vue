<script setup lang="ts">
/**
 * An image with zoom and pan and rectangles over it (ADR 2 §11): the wheel zooms around the pointer,
 * dragging pans (tool `pan`, the middle button, or anywhere when nothing can be drawn) or draws a box
 * (tool `draw`, emitted in whole original pixels). Keys while focused: arrows nudge the selection
 * (Shift ×10, Alt resizes it), Esc clears it, + / − zoom, 0 fits, 1 shows original pixels.
 *
 * Coordinates are original pixels of the picture as people see it (`width` × `height`, the version's
 * meta). A large image shows `src` (a scaled PNG) until the zoom needs more pixels than it has, then
 * `full` (the bytes as uploaded) on top once loaded.
 */
import { computed, ref, watch } from "vue";
import { useResizeObserver } from "@vueuse/core";
import { boxBetween, nudgeBox, type Box } from "@/lib/sources/viewSelectors";
import { fitView, frameView, minScale, toImage, toScreen, zoomAt, type View } from "./imageView";

export interface ImageMark {
    box: Box;
    /** `cited`: the selection or the cited span (blue); `prev`: the span before a newer version (amber). */
    tone: "cited" | "prev";
}

const props = defineProps<{
    src: string;
    full?: string | null;
    /** Pixels of `src` per original pixel (1 = `src` is the original). */
    srcScale?: number;
    width: number;
    height: number;
    marks: ImageMark[];
    /** The selection arrows nudge (null: nothing to nudge). */
    selection?: Box | null;
    tool: "draw" | "pan";
    /** Whether boxes can be drawn at all (view and pick mode). */
    selectable: boolean;
    /** The box focus starts on (null: the whole image). */
    frame?: Box | null;
    label: string;
}>();
const emit = defineEmits<{ draw: [box: Box]; clear: []; zoom: [scale: number] }>();

const host = ref<HTMLElement | null>(null);
const size = ref({ w: 0, h: 0 });
const view = ref<View>({ scale: 1, x: 0, y: 0 });
/** The view follows the viewport's size until someone zooms or pans. */
let auto = true;
const draft = ref<Box | null>(null);
const fullLoaded = ref(false);
let drag: { kind: "pan" | "draw"; sx: number; sy: number; vx: number; vy: number; ix: number; iy: number; id: number } | null = null;

const whole = computed<Box>(() => ({ x0: 0, y0: 0, x1: props.width, y1: props.height }));
const fit = computed(() => fitView(size.value.w, size.value.h, whole.value).scale);
const wantFull = computed(() => !!props.full && view.value.scale > (props.srcScale ?? 1) * (window.devicePixelRatio || 1) * 0.75);
const imgBox = computed(() => toScreen(view.value, whole.value));
const pixelated = computed(() => view.value.scale >= 3);

function reset(): void {
    if (!size.value.w || !size.value.h) return;
    view.value = frameView(size.value.w, size.value.h, props.width, props.height, props.frame ?? null);
    auto = true;
}
useResizeObserver(host, (entries) => {
    const r = entries[0]?.contentRect;
    if (!r) return;
    size.value = { w: r.width, h: r.height };
    if (auto) reset();
});
watch(() => [props.width, props.height, props.src, props.frame?.x0, props.frame?.y0, props.frame?.x1, props.frame?.y1], reset);
watch(() => props.full, () => (fullLoaded.value = false));
watch(() => view.value.scale, (s) => emit("zoom", s), { immediate: true });

function local(e: { clientX: number; clientY: number }) {
    const r = host.value!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
}

function zoomBy(factor: number, at?: { x: number; y: number }): void {
    const p = at ?? { x: size.value.w / 2, y: size.value.h / 2 };
    view.value = zoomAt(view.value, factor, p.x, p.y, minScale(fit.value));
    auto = false;
}
function actual(): void {
    zoomBy(1 / view.value.scale);
}

function onWheel(e: WheelEvent): void {
    e.preventDefault();
    const delta = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
    zoomBy(Math.exp(-delta * 0.0015), local(e));
}

function onDown(e: PointerEvent): void {
    if (e.button !== 0 && e.button !== 1) return;
    e.preventDefault();
    host.value?.focus({ preventScroll: true });
    const p = local(e);
    const at = toImage(view.value, p.x, p.y);
    const kind = e.button === 0 && props.selectable && props.tool === "draw" ? "draw" : "pan";
    drag = { kind, sx: p.x, sy: p.y, vx: view.value.x, vy: view.value.y, ix: at.x, iy: at.y, id: e.pointerId };
    host.value?.setPointerCapture(e.pointerId);
}

function onMove(e: PointerEvent): void {
    if (!drag || e.pointerId !== drag.id) return;
    const p = local(e);
    if (drag.kind === "pan") {
        view.value = { ...view.value, x: drag.vx + p.x - drag.sx, y: drag.vy + p.y - drag.sy };
        auto = false;
        return;
    }
    if (Math.hypot(p.x - drag.sx, p.y - drag.sy) < 4) return;
    draft.value = boxBetween({ x: drag.ix, y: drag.iy }, toImage(view.value, p.x, p.y), props.width, props.height);
}

function onUp(e: PointerEvent): void {
    if (!drag || e.pointerId !== drag.id) return;
    const box = drag.kind === "draw" ? draft.value : null;
    drag = null;
    draft.value = null;
    if (box) emit("draw", box);
}

const STEPS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

function onKey(e: KeyboardEvent): void {
    if (e.ctrlKey || e.metaKey) return;
    const step = STEPS[e.key];
    if (step && props.selectable && props.selection) {
        const n = e.shiftKey ? 10 : 1;
        emit("draw", nudgeBox(props.selection, step[0] * n, step[1] * n, props.width, props.height, e.altKey));
    } else if (e.key === "Escape" && props.selectable && props.selection) emit("clear");
    else if (e.key === "+" || e.key === "=") zoomBy(1.25);
    else if (e.key === "-") zoomBy(0.8);
    else if (e.key === "0") reset();
    else if (e.key === "1") actual();
    else return;
    e.preventDefault();
    e.stopPropagation();
}

const style = (b: Box) => {
    const s = toScreen(view.value, b);
    return { left: `${s.left}px`, top: `${s.top}px`, width: `${s.width}px`, height: `${s.height}px` };
};

defineExpose({ zoomIn: () => zoomBy(1.25), zoomOut: () => zoomBy(0.8), fit: reset, actual });
</script>

<template>
    <div
        ref="host"
        class="relative h-full min-h-0 w-full touch-none overflow-hidden bg-muted/40 outline-none select-none focus-visible:ring-1 focus-visible:ring-ring focus-visible:ring-inset"
        :class="selectable && tool === 'draw' ? 'cursor-crosshair' : 'cursor-grab active:cursor-grabbing'"
        tabindex="0"
        role="group"
        :aria-label="label"
        data-image-canvas
        @wheel="onWheel"
        @pointerdown="onDown"
        @pointermove="onMove"
        @pointerup="onUp"
        @pointercancel="onUp"
        @keydown="onKey"
        @auxclick.prevent
    >
        <img
            :src="src"
            alt=""
            draggable="false"
            class="pointer-events-none absolute max-w-none origin-top-left"
            :class="pixelated && 'pixelated'"
            :style="{ left: `${imgBox.left}px`, top: `${imgBox.top}px`, width: `${imgBox.width}px`, height: `${imgBox.height}px` }"
            data-image-preview
        />
        <img
            v-if="full && (wantFull || fullLoaded)"
            v-show="fullLoaded"
            :src="full"
            alt=""
            draggable="false"
            class="pointer-events-none absolute max-w-none origin-top-left"
            :class="pixelated && 'pixelated'"
            :style="{ left: `${imgBox.left}px`, top: `${imgBox.top}px`, width: `${imgBox.width}px`, height: `${imgBox.height}px` }"
            data-image-full
            @load="fullLoaded = true"
        />
        <div
            v-for="(m, i) in marks"
            :key="`${m.tone}:${i}`"
            class="src-rect pointer-events-none absolute"
            :class="m.tone === 'prev' && 'src-prev'"
            :style="style(m.box)"
            :data-image-mark="m.tone"
        />
        <div v-if="draft" class="src-rect src-draft pointer-events-none absolute" :style="style(draft)" data-image-draft />
    </div>
</template>
