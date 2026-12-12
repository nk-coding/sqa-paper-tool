<script setup lang="ts">
/** Side panel of the rail's Search & replace section. */
import { useI18n } from "vue-i18n";
import ProjectSearch from "../search/ProjectSearch.vue";
import PanelHeader from "./PanelHeader.vue";

const { t } = useI18n();
const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
</script>

<template>
    <div class="flex h-full min-h-0 flex-col">
        <PanelHeader :title="`${t('shell.project.search')} (${isMac ? '⇧⌘F' : 'Ctrl+Shift+F'})`" />
        <ProjectSearch class="min-h-0 flex-1" />
    </div>
</template>
