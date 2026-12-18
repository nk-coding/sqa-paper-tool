<script setup lang="ts">
/**
 * `/p/:projectId/pdf` (members) and `/s/:token/pdf` (guests of a share link, who see the compiled
 * PDF in the shell too): the manuscript PDF in a window of its own, opened from the editor's PDF bar
 * (docs/develop/pdf-window.md). Resolves a share link to its project, then shows the PdfWindow.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";
import PdfWindow from "@/components/editor/pdf/PdfWindow.vue";
import { errorText } from "@/lib/api";
import { projectsApi } from "@/lib/writing/api";

const props = defineProps<{ projectId?: string; shareToken?: string }>();
const { t } = useI18n();
const route = useRoute();
const resolved = ref<string | null>(null);
const error = ref<string | null>(null);
const openerId = computed(() => (typeof route.query.from === "string" ? route.query.from : null));

watch(
    () => [props.projectId, props.shareToken],
    async () => {
        resolved.value = props.projectId ?? null;
        error.value = null;
        if (!props.shareToken) return;
        try {
            resolved.value = (await projectsApi.resolveShare(props.shareToken)).project_id;
        } catch (err) {
            error.value = t("editor.guest.invalid", { detail: errorText(err) });
        }
    },
    { immediate: true },
);
</script>

<template>
    <p v-if="error" class="m-auto max-w-md p-6 text-center text-sm text-muted-foreground">{{ error }}</p>
    <PdfWindow v-else-if="resolved" :key="resolved" :project-id="resolved" :share-token="shareToken ?? null" :opener-id="openerId" />
</template>
