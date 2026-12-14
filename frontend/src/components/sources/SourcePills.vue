<script setup lang="ts">
/** A source's pills: `v3`, confidential, changed upstream, lost (tooltips say what each means). */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { TooltipHint } from "@/components/ui/tooltip";
import type { SourceBrief } from "@/lib/sources/types";
import { sourcePills } from "./kinds";

const props = defineProps<{ source: Pick<SourceBrief, "head" | "confidential" | "citations">; only?: string[] }>();
const { t } = useI18n();
const pills = computed(() => sourcePills(props.source).filter((p) => !props.only || props.only.includes(p.id)));
</script>

<template>
    <span class="inline-flex shrink-0 items-center gap-1">
        <TooltipHint v-for="p in pills" :key="p.id" :text="t(p.hint, { n: p.n ?? 0 }, p.n ?? 0)">
            <span class="inline-flex items-center rounded-full px-1.5 py-px text-[10px] leading-4 font-medium whitespace-nowrap" :class="p.tone" :data-source-pill="p.id">
                {{ t(p.label, { n: p.n ?? 0 }, p.n ?? 0) }}
            </span>
        </TooltipHint>
    </span>
</template>
