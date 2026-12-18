<script setup lang="ts">
/**
 * The build state at the left end of a manuscript PDF's bar (PdfPane, the PDF window): a spinner
 * while a build runs, and the latest build's status pill when it is not the one shown (it is newer,
 * running or failed). `open-problems` makes the pill a button.
 */
import { computed } from "vue";
import { LoaderCircle } from "@lucide/vue";
import type { Builds } from "../shell/builds";
import type { Build } from "@/lib/writing/types";
import BuildStatusBadge from "../shell/BuildStatusBadge.vue";

const props = defineProps<{
    builds: Pick<Builds, "lastBuild" | "running" | "compiling" | "error">;
    shown: Build | null;
    onOpenProblems?: () => void;
}>();
const last = computed(() => props.builds.lastBuild.value);
</script>

<template>
    <LoaderCircle v-if="builds.running.value" class="size-4 shrink-0 animate-spin text-muted-foreground" data-pdf-build-running />
    <span v-if="last && last !== shown" class="min-w-0 shrink-0">
        <BuildStatusBadge
            :build="last"
            :compiling="builds.compiling.value"
            :error="builds.error.value"
            :interactive="!!onOpenProblems"
            @open="onOpenProblems?.()"
        />
    </span>
</template>
