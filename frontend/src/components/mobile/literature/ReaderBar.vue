<script setup lang="ts">
/**
 * The paper reader's one slim bar on a phone (ADR 7 §3): the Text | PDF switch at its start and "Ask the
 * agent" at its end, in one band (MobileBand) instead of a switch band above and a button bar below. Both
 * are drawn small (the shared segmented switch, a 28 px outline button); their tap targets stay 44 px
 * (the `.phone` hit area, index.css).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { BotMessageSquare } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import Segmented from "@/components/editor/shell/Segmented.vue";
import MobileBand from "../MobileBand.vue";
import type { ReaderMode } from "./readerText";

const emit = defineEmits<{ ask: [] }>();
const mode = defineModel<ReaderMode>({ required: true });
const { t } = useI18n();
const MODES = computed(() => [
    { value: "text" as const, label: t("mobile.reader.text") },
    { value: "pdf" as const, label: t("mobile.reader.pdf") },
]);
</script>

<template>
    <MobileBand data-reader-bar>
        <Segmented v-model="mode" :options="MODES" :label="t('mobile.reader.view')" data-reader-mode />
        <Button variant="outline" size="xs" class="ml-auto h-7 min-w-0 shrink px-2.5 text-xs" data-reader-ask @click="emit('ask')">
            <BotMessageSquare class="size-3.5" aria-hidden="true" /><span class="truncate">{{ t("mobile.reader.ask") }}</span>
        </Button>
    </MobileBand>
</template>
