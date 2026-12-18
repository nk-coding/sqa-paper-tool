<script setup lang="ts">
/** The PDF reader's search: the shared find bar (`FindBar`) plus why a scan finds nothing. */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import FindBar from "@/components/common/find/FindBar.vue";

defineProps<{
    modelValue: string;
    count: number;
    /** 1-based index of the active hit (0 when there are none). */
    current: number;
    /** True when this PDF has no text layer → in-document search can't match. */
    noTextLayer: boolean;
    /** The document's text is still being read: no count to show yet. */
    indexing?: boolean;
}>();
const emit = defineEmits<{ "update:modelValue": [value: string]; next: []; prev: []; close: [] }>();
const { t } = useI18n();

const bar = ref<InstanceType<typeof FindBar> | null>(null);
defineExpose({ focus: () => bar.value?.focus() });
</script>

<template>
    <FindBar
        ref="bar"
        :model-value="modelValue"
        :count="count"
        :current="current"
        :indexing="indexing"
        :placeholder="t('pdf.search.placeholder')"
        @update:model-value="(v: string) => emit('update:modelValue', v)"
        @next="emit('next')"
        @prev="emit('prev')"
        @close="emit('close')"
    />
    <!-- A scan without a text layer: explain why nothing is found here. -->
    <p
        v-if="noTextLayer"
        class="shrink-0 border-b border-seam bg-amber-50 px-3 py-1.5 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
    >
        {{ t("pdf.search.noTextLayer") }}
    </p>
</template>
