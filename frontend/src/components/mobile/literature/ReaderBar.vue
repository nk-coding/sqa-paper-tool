<script setup lang="ts">
/**
 * The paper reader's one slim bar on a phone (ADR 7 §3): the Text | PDF switch at its start and "Ask the
 * agent" at its end, in a 44 px band instead of a switch band above and a button bar below. What shows
 * is small (a 28 px segmented switch, a 28 px outline button); each control's box is the full 44 px of
 * the band, so the finger's target stays (the `.phone` touch rule, index.css).
 */
import { useI18n } from "vue-i18n";
import { BotMessageSquare } from "@lucide/vue";
import type { ReaderMode } from "./readerText";

const emit = defineEmits<{ ask: [] }>();
const mode = defineModel<ReaderMode>({ required: true });
const { t } = useI18n();
const MODES: { value: ReaderMode; label: string }[] = [
    { value: "text", label: "mobile.reader.text" },
    { value: "pdf", label: "mobile.reader.pdf" },
];
/** A 44 px box around the visible part (the `span`), which carries the look and the focus ring. */
const TARGET = "group flex h-11 shrink-0 items-center outline-none";
const RING = "group-focus-visible:ring-3 group-focus-visible:ring-ring/50";
</script>

<template>
    <div class="flex h-11 shrink-0 items-center gap-2 bg-panel-header px-2" data-reader-bar>
        <div class="flex h-7 items-center rounded-md bg-tab-band px-0.5 text-xs whitespace-nowrap" role="radiogroup" :aria-label="t('mobile.reader.view')" data-reader-mode>
            <button
                v-for="o in MODES"
                :key="o.value"
                type="button"
                role="radio"
                :aria-checked="mode === o.value"
                :class="TARGET"
                @click="mode = o.value"
            >
                <span
                    class="flex h-6 items-center rounded px-3 transition-colors"
                    :class="[RING, mode === o.value ? 'bg-tab-active font-medium text-foreground shadow-xs' : 'text-tab-fg-muted']"
                >{{ t(o.label) }}</span>
            </button>
        </div>
        <button type="button" :class="[TARGET, 'ml-auto min-w-0']" data-reader-ask @click="emit('ask')">
            <span class="flex h-7 min-w-0 items-center gap-1.5 rounded-md border border-border bg-background px-2.5 text-xs font-medium" :class="RING">
                <BotMessageSquare class="size-3.5 shrink-0" aria-hidden="true" /><span class="truncate">{{ t("mobile.reader.ask") }}</span>
            </span>
        </button>
    </div>
</template>
