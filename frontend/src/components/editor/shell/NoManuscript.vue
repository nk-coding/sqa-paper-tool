<script setup lang="ts">
/** The main area of a related-work-only project where a manuscript would be: say so, offer to add one. */
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import { FilePlus2 } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { useProjectShell } from "@/components/layout/projectShell";
import { PROJECT_SETTINGS_QUERY } from "@/components/settings/dialogQuery";
import WorkbenchBar from "./WorkbenchBar.vue";

const { t } = useI18n();
const shell = useProjectShell()!;
</script>

<template>
    <WorkbenchBar />
    <div class="sheet flex min-h-0 flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
        <p class="max-w-sm text-sm text-muted-foreground">{{ t("editor.manuscript.none") }}</p>
        <Button v-if="shell.canEdit.value && !shell.guest" as-child size="sm" variant="outline">
            <RouterLink :to="{ query: { [PROJECT_SETTINGS_QUERY]: 'manuscript' } }"><FilePlus2 />{{ t("editor.manuscript.add") }}</RouterLink>
        </Button>
    </div>
</template>
