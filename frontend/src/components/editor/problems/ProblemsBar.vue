<script setup lang="ts">
/** The collapsed Problems panel: counts of the latest build (unresolved citations as warnings), click to open it. */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronUp } from "@lucide/vue";
import { countsWithCites } from "@/lib/writing/diagnostics";
import { useSession } from "../shell/inject";
import SeverityCounts from "./SeverityCounts.vue";

const { t } = useI18n();
const session = useSession();
const counts = computed(() => countsWithCites(session.builds.lastBuild.value, session.cites.list.value.map((u) => u.key)));
</script>

<template>
    <button
        type="button"
        class="flex h-8 shrink-0 items-center gap-3 border-t border-border bg-panel-header px-3 text-xs text-muted-foreground hover:text-foreground"
        @click="session.problemsOpen.value = true"
    >
        <span class="font-medium">{{ t("editor.problems.title") }}</span>
        <SeverityCounts :counts="counts" />
        <ChevronUp class="ml-auto size-3.5" />
    </button>
</template>
