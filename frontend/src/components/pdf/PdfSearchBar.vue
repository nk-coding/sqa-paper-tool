<script setup lang="ts">
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { watchDebounced } from "@vueuse/core";
import { ChevronDown, ChevronUp, Search, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";

const props = defineProps<{
    modelValue: string;
    count: number;
    /** 1-based index of the active hit (0 when there are none). */
    current: number;
    /** True when this PDF has no text layer → in-document search can't match. */
    noTextLayer: boolean;
    /** The document's text is still being read: no count to show yet. */
    indexing?: boolean;
}>();

const emit = defineEmits<{
    "update:modelValue": [value: string];
    next: [];
    prev: [];
    close: [];
}>();

const { t } = useI18n();

// Local buffer so typing stays responsive; the match recompute upstream is
// debounced to avoid churn on very large documents.
const text = ref(props.modelValue);
watch(
    () => props.modelValue,
    (v) => {
        if (v !== text.value) text.value = v;
    },
);
watchDebounced(text, (v) => emit("update:modelValue", v), { debounce: 150 });

const inputEl = ref<HTMLInputElement | null>(null);
defineExpose({
    focus: () => {
        inputEl.value?.focus();
        inputEl.value?.select();
    },
});

function onEnter(e: KeyboardEvent) {
    // Flush the debounce: Enter right after typing searches what was typed.
    if (text.value !== props.modelValue) {
        emit("update:modelValue", text.value);
        return;
    }
    if (e.shiftKey) emit("prev");
    else emit("next");
}
</script>

<template>
    <div class="flex shrink-0 items-center gap-1 border-b border-seam bg-background px-2 py-1">
        <Search class="size-4 shrink-0 text-muted-foreground" />
        <input
            ref="inputEl"
            v-model="text"
            type="text"
            spellcheck="false"
            class="h-8 min-w-0 flex-1 bg-transparent px-1 text-sm outline-none placeholder:text-muted-foreground"
            :placeholder="t('pdf.search.placeholder')"
            :aria-label="t('pdf.search.placeholder')"
            @keydown.enter.prevent="onEnter"
            @keydown.esc.prevent="emit('close')"
        />
        <span class="shrink-0 whitespace-nowrap text-xs tabular-nums text-muted-foreground">
            <template v-if="text.trim() && count">{{ current }} / {{ count }}</template>
            <template v-else-if="text.trim() && indexing">{{ t("pdf.search.indexing") }}</template>
            <template v-else-if="text.trim()">{{ t("pdf.search.none") }}</template>
        </span>
        <TooltipButton
            variant="ghost"
            size="icon-sm"
            :disabled="!count"
            :tooltip="t('pdf.search.prev')"
            @click="emit('prev')"
        >
            <ChevronUp class="size-4" />
        </TooltipButton>
        <TooltipButton
            variant="ghost"
            size="icon-sm"
            :disabled="!count"
            :tooltip="t('pdf.search.next')"
            @click="emit('next')"
        >
            <ChevronDown class="size-4" />
        </TooltipButton>
        <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('pdf.search.close')" @click="emit('close')">
            <X class="size-4" />
        </TooltipButton>
    </div>
    <!-- A scan without a text layer: explain why nothing is found here. -->
    <p
        v-if="noTextLayer"
        class="shrink-0 border-b border-seam bg-amber-50 px-3 py-1.5 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
    >
        {{ t("pdf.search.noTextLayer") }}
    </p>
</template>
