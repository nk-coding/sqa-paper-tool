<script setup lang="ts">
/**
 * A drop target for PDF files around its slot. Emits `files` with the PDFs
 * dropped (others are ignored; `anyFile`: every file); shows a veil with `label` while dragging.
 */
import { computed, ref } from "vue";
import { isPdfFile } from "@/components/pdf/upload";

const props = defineProps<{ label?: string; disabled?: boolean; anyFile?: boolean }>();
const emit = defineEmits<{ files: [File[]] }>();

const depth = ref(0);
const dragging = computed(() => depth.value > 0);

function hasFiles(e: DragEvent) {
    return !!e.dataTransfer?.types.includes("Files");
}
function onEnter(e: DragEvent) {
    if (hasFiles(e)) depth.value++;
}
function onLeave(e: DragEvent) {
    if (hasFiles(e)) depth.value = Math.max(0, depth.value - 1);
}
function onDrop(e: DragEvent) {
    depth.value = 0;
    const files = [...(e.dataTransfer?.files ?? [])].filter((f) => props.anyFile || isPdfFile(f));
    if (files.length) emit("files", files);
}
</script>

<template>
    <div class="relative" @dragenter.prevent="onEnter" @dragover.prevent @dragleave.prevent="onLeave" @drop.prevent="onDrop">
        <slot />
        <div
            v-if="dragging && !disabled"
            class="pointer-events-none absolute inset-0 z-20 flex items-center justify-center rounded-[inherit] border-2 border-dashed border-accent-blue bg-background/80 text-sm font-medium text-accent-blue-ink"
        >
            {{ label }}
        </div>
    </div>
</template>
