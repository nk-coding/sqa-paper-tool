<script setup lang="ts">
/**
 * Status of a build with its error/warning counts, as a pill. `interactive`: a button that emits
 * `open` (the editor opens its Problems panel); otherwise a plain pill (the PDF window).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { TooltipHint } from "@/components/ui/tooltip";
import { countsOf } from "@/lib/writing/diagnostics";
import type { Build } from "@/lib/writing/types";
import SeverityCounts from "../problems/SeverityCounts.vue";

const props = defineProps<{ build: Build | null; compiling: boolean; error: string | null; interactive?: boolean }>();
const emit = defineEmits<{ open: [] }>();
const { t } = useI18n();
const counts = computed(() => countsOf(props.build));

const status = computed(() => (props.compiling ? "running" : (props.build?.status ?? "none")));
const tone = computed(() => {
    switch (status.value) {
        case "success": return counts.value.errors ? "bg-accent-amber/15 text-accent-amber" : "bg-house-in/15 text-house-in";
        case "running": return "bg-accent-blue/15 text-accent-blue";
        case "none": return "bg-muted text-muted-foreground";
        default: return "bg-destructive/15 text-destructive";
    }
});
const hint = computed(() => props.error ?? (props.interactive ? t("editor.build.openProblems") : null));
</script>

<template>
    <TooltipHint :text="hint" side="bottom">
        <component
            :is="interactive ? 'button' : 'span'"
            :type="interactive ? 'button' : undefined"
            class="flex h-6 items-center gap-2 rounded-full px-2.5 text-[11px] font-medium"
            :class="tone"
            data-build-status
            @click="interactive && emit('open')"
        >
            <span>{{ t(`editor.build.status.${status}`) }}</span>
            <SeverityCounts v-if="build && status !== 'running'" :counts="{ errors: counts.errors, warnings: counts.warnings }" class="font-normal" />
        </component>
    </TooltipHint>
</template>
