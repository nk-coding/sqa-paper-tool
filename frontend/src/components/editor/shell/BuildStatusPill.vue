<script setup lang="ts">
/** Status of the latest build with its error/warning counts; a click opens the Problems panel. */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { TooltipHint } from "@/components/ui/tooltip";
import { countsOf } from "@/lib/writing/diagnostics";
import SeverityCounts from "../problems/SeverityCounts.vue";
import { useSession } from "./inject";

const { t } = useI18n();
const session = useSession();
const build = computed(() => session.builds.lastBuild.value);
const counts = computed(() => countsOf(build.value));

const status = computed(() => (session.builds.compiling.value ? "running" : (build.value?.status ?? "none")));
const tone = computed(() => {
    switch (status.value) {
        case "success": return counts.value.errors ? "bg-accent-amber/15 text-accent-amber" : "bg-house-in/15 text-house-in";
        case "running": return "bg-accent-blue/15 text-accent-blue";
        case "none": return "bg-muted text-muted-foreground";
        default: return "bg-destructive/15 text-destructive";
    }
});
</script>

<template>
    <TooltipHint :text="session.builds.error.value ?? t('editor.build.openProblems')" side="bottom">
        <button
            type="button"
            class="flex h-6 items-center gap-2 rounded-full px-2.5 text-[11px] font-medium"
            :class="tone"
            @click="session.problemsOpen.value = true"
        >
            <span>{{ t(`editor.build.status.${status}`) }}</span>
            <SeverityCounts v-if="build && status !== 'running'" :counts="{ errors: counts.errors, warnings: counts.warnings }" class="font-normal" />
        </button>
    </TooltipHint>
</template>
