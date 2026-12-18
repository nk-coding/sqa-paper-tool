<script setup lang="ts">
/**
 * The left edge of the review margin (or PDF review rail) as a sash: drag to resize, arrow keys in
 * steps, double-click back to the initial width. Looks like the workbench's splitters (ResizableHandle
 * `gap`): nothing at rest, the groove lights up in the focus blue under the pointer and while dragging.
 * Dragging left widens the margin (it sits at the right).
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { MARGIN_WIDTH, marginWidth, setMarginWidth } from "@/lib/annotations/marginWidth";

const { t } = useI18n();
const drag = ref<{ x: number; width: number } | null>(null);

function down(e: PointerEvent) {
    if (e.button !== 0) return;
    e.preventDefault();
    (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
    const column = (e.currentTarget as HTMLElement).parentElement;
    drag.value = { x: e.clientX, width: column?.getBoundingClientRect().width || marginWidth.value };
}
function move(e: PointerEvent) {
    if (drag.value) setMarginWidth(drag.value.width + drag.value.x - e.clientX);
}
function key(e: KeyboardEvent) {
    const by = { ArrowLeft: MARGIN_WIDTH.step, ArrowRight: -MARGIN_WIDTH.step }[e.key];
    if (!by) return;
    e.preventDefault();
    setMarginWidth(marginWidth.value + by);
}
</script>

<template>
    <div
        role="separator"
        aria-orientation="vertical"
        tabindex="0"
        :aria-label="t('annotations.margin.resize')"
        :aria-valuenow="marginWidth"
        :aria-valuemin="MARGIN_WIDTH.min"
        :aria-valuemax="MARGIN_WIDTH.max"
        :data-dragging="drag ? '' : undefined"
        class="group absolute inset-y-0 -left-1 z-(--z-sticky) w-2 cursor-col-resize touch-none outline-none"
        data-testid="margin-resize"
        @pointerdown="down"
        @pointermove="move"
        @pointerup="drag = null"
        @pointercancel="drag = null"
        @lostpointercapture="drag = null"
        @dblclick="setMarginWidth(MARGIN_WIDTH.initial)"
        @keydown="key"
    >
        <div
            class="pointer-events-none absolute inset-y-0 left-1/2 w-1 -translate-x-1/2 transition-colors duration-75
                   group-hover:bg-accent-blue group-hover:delay-150 group-focus-visible:bg-accent-blue group-data-dragging:bg-accent-blue group-data-dragging:delay-0"
        />
    </div>
</template>
