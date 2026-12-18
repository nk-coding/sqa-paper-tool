<script setup lang="ts">
/** Status of the project's latest build with its error/warning counts; a click opens the Problems panel. */
import BuildStatusBadge from "./BuildStatusBadge.vue";
import { useSession } from "./inject";

defineProps<{ compact?: boolean }>();
const session = useSession();
</script>

<template>
    <BuildStatusBadge
        :build="session.builds.lastBuild.value"
        :compiling="session.builds.compiling.value"
        :error="session.builds.error.value"
        interactive
        :compact="compact"
        @open="session.problemsOpen.value = true"
    />
</template>
