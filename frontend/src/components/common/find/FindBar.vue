<script setup lang="ts">
/**
 * The find bar of every viewer: query, "n / total", previous / next, close. The PDF reader's search
 * (`PdfSearchBar`) and the find-in-page scopes (`Findable`) draw it. Enter / Shift+Enter step, Esc
 * closes. Typing is buffered and handed on debounced, so large documents are not searched per key.
 */
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { watchDebounced } from "@vueuse/core";
import { ChevronDown, ChevronUp, Search, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const props = defineProps<{
    modelValue: string;
    count: number;
    /** 1-based index of the active hit (0 when there are none). */
    current: number;
    /** The text is still being read: no count to show yet. */
    indexing?: boolean;
    /** What is searched ("Search in document …"); default: find in this view. */
    placeholder?: string;
}>();
const emit = defineEmits<{ "update:modelValue": [value: string]; next: []; prev: []; close: [] }>();
const { t } = useI18n();

const text = ref(props.modelValue);
watch(() => props.modelValue, (v) => {
    if (v !== text.value) text.value = v;
});
watchDebounced(text, (v) => emit("update:modelValue", v), { debounce: 150 });

const inputEl = ref<InstanceType<typeof Input> | null>(null);
defineExpose({
    focus: () => {
        inputEl.value?.el?.focus();
        inputEl.value?.el?.select();
    },
});

function onEnter(e: KeyboardEvent) {
    // Flush the debounce: Enter right after typing searches what was typed.
    if (text.value !== props.modelValue) return emit("update:modelValue", text.value);
    if (e.shiftKey) emit("prev");
    else emit("next");
}
</script>

<template>
    <div class="flex shrink-0 items-center gap-1 border-b border-seam bg-background px-2 py-1" role="search" data-find-bar data-find-skip>
        <Search class="size-4 shrink-0 text-muted-foreground" />
        <Input
            ref="inputEl"
            v-model="text"
            type="text"
            spellcheck="false"
            class="h-7 min-w-0 flex-1 px-2"
            :placeholder="placeholder ?? t('shell.find.placeholder')"
            :aria-label="placeholder ?? t('shell.find.placeholder')"
            @keydown.enter.prevent="onEnter"
            @keydown.esc.prevent.stop="emit('close')"
        />
        <span class="shrink-0 whitespace-nowrap text-xs tabular-nums text-muted-foreground" aria-live="polite" data-find-count>
            <template v-if="text.trim() && count">{{ current }} / {{ count }}</template>
            <template v-else-if="text.trim() && indexing">{{ t("shell.find.indexing") }}</template>
            <template v-else-if="text.trim()">{{ t("shell.find.none") }}</template>
        </span>
        <TooltipButton variant="ghost" size="icon-sm" :disabled="!count" :tooltip="t('shell.find.prev')" @click="emit('prev')">
            <ChevronUp class="size-4" />
        </TooltipButton>
        <TooltipButton variant="ghost" size="icon-sm" :disabled="!count" :tooltip="t('shell.find.next')" @click="emit('next')">
            <ChevronDown class="size-4" />
        </TooltipButton>
        <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('shell.find.close')" @click="emit('close')">
            <X class="size-4" />
        </TooltipButton>
    </div>
</template>
