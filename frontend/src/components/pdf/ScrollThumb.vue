<script setup lang="ts">
import { computed, ref } from "vue";
import { useEventListener, useResizeObserver } from "@vueuse/core";

/**
 * The reader's scrollbar, drawn rather than the operating system's (the page
 * scroller is `scrollbar-none`, like every scroller in the app).
 *
 * `target` is the box that scrolls; `content` is what makes it scroll. Both,
 * because pages get their real size as their proxies arrive and again on every
 * zoom, so the scroll height changes without the scroller being resized.
 */
const props = defineProps<{
    target: HTMLElement | null;
    content: HTMLElement | null;
}>();

const scrollTop = ref(0);
const scrollHeight = ref(0);
const clientHeight = ref(0);

function measure() {
    const el = props.target;
    if (!el) return;
    scrollTop.value = el.scrollTop;
    scrollHeight.value = el.scrollHeight;
    clientHeight.value = el.clientHeight;
}

useEventListener(() => props.target, "scroll", measure, { passive: true });
useResizeObserver(() => props.target, measure);
useResizeObserver(() => props.content, measure);

/** Below this the thumb would be a dot with no grip. Same floor as the app's. */
const MIN_THUMB_PX = 24;

const scrollable = computed(() => Math.max(0, scrollHeight.value - clientHeight.value));
const visible = computed(() => scrollable.value > 1);
const thumbHeight = computed(() => {
    if (!scrollHeight.value) return MIN_THUMB_PX;
    const proportional = (clientHeight.value / scrollHeight.value) * clientHeight.value;
    return Math.min(clientHeight.value, Math.max(MIN_THUMB_PX, proportional));
});
const thumbTop = computed(() => {
    const travel = clientHeight.value - thumbHeight.value;
    if (travel <= 0 || scrollable.value === 0) return 0;
    return (scrollTop.value / scrollable.value) * travel;
});

// --- Dragging the thumb ---------------------------------------------------
const dragging = ref(false);
let grabbedAt = 0;
let grabbedTop = 0;

function onPointerDown(event: PointerEvent) {
    const el = props.target;
    if (!el || event.button !== 0) return;
    // Not a click into the document: this is the bar, not a place in the text.
    event.preventDefault();
    (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
    dragging.value = true;
    grabbedAt = event.clientY;
    grabbedTop = el.scrollTop;
}

function onPointerMove(event: PointerEvent) {
    const el = props.target;
    if (!dragging.value || !el) return;
    const travel = clientHeight.value - thumbHeight.value;
    if (travel <= 0) return;
    el.scrollTop = grabbedTop + ((event.clientY - grabbedAt) / travel) * scrollable.value;
    measure();
}

function onPointerUp(event: PointerEvent) {
    if (!dragging.value) return;
    dragging.value = false;
    (event.currentTarget as HTMLElement).releasePointerCapture(event.pointerId);
}
</script>

<template>
    <!-- Shown while the reader is hovered or the thumb is being dragged, the
         same "only when it is your business" as everywhere else in the app.
         `v-show`, not `v-if`: a bar that is not needed yet is a bar that is
         about to be, and mounting one the moment a document gets long enough
         is the flicker this replaced. -->
    <div
        v-show="visible"
        data-slot="scroll-thumb"
        class="absolute right-0 top-0 z-10 flex w-2.5 touch-none select-none border-l
               border-l-transparent p-px opacity-0 transition-opacity
               group-hover/scroll:opacity-100"
        :class="{ 'opacity-100': dragging }"
        :style="{ height: `${clientHeight}px` }"
        @pointerdown="onPointerDown"
        @pointermove="onPointerMove"
        @pointerup="onPointerUp"
        @pointercancel="onPointerUp"
    >
        <div
            class="relative flex-1 rounded-full bg-border"
            :style="{
                height: `${thumbHeight}px`,
                transform: `translateY(${thumbTop}px)`,
            }"
        />
    </div>
</template>
