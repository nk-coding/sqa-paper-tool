<script setup lang="ts">
/**
 * Project settings, General: the title (editors rename); for the owner, making a copy of the project
 * (ADR 3 §7) and the recent confidentiality changes (ADR 3 §3).
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { CopyPlus } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import CopyProjectDialog from "@/components/editor/shell/CopyProjectDialog.vue";
import ConfidentialityChanges from "@/components/confidential/ConfidentialityChanges.vue";
import { useProjectShell } from "@/components/layout/projectShell";

const { t } = useI18n();
const shell = useProjectShell()!;
const project = computed(() => shell.project.value);
const owner = computed(() => shell.role.value === "owner");
const title = ref("");
const copyOpen = ref(false);
watch(() => project.value?.title, (v) => (title.value = v ?? ""), { immediate: true });

async function rename() {
    const next = title.value.trim();
    if (next && next !== project.value?.title) await shell.session.value?.updateProject({ title: next });
}
</script>

<template>
    <section v-if="project" class="space-y-3" data-testid="project-general">
        <h2 class="text-sm font-semibold">{{ t("editor.settings.general") }}</h2>
        <form class="space-y-1" @submit.prevent="rename">
            <Label for="project-title" class="text-xs">{{ t("editor.project.title") }}</Label>
            <div class="flex flex-wrap items-center gap-2">
                <Input id="project-title" v-model="title" :disabled="!shell.canEdit.value" class="h-8 w-80 text-sm" maxlength="200" />
                <Button v-if="shell.canEdit.value" type="submit" size="sm" variant="outline" :disabled="!title.trim() || title.trim() === project.title">
                    {{ t("editor.project.rename") }}
                </Button>
            </div>
        </form>
        <p v-if="shell.session.value?.error.value" class="text-xs text-destructive">{{ shell.session.value.error.value }}</p>
    </section>
    <section v-if="project && owner" class="space-y-2">
        <h2 class="text-sm font-semibold">{{ t("editor.copy.title") }}</h2>
        <p class="max-w-lg text-xs text-muted-foreground">{{ t("editor.copy.intro") }}</p>
        <Button type="button" size="sm" variant="outline" @click="copyOpen = true"><CopyPlus />{{ t("editor.copy.title") }}</Button>
        <CopyProjectDialog v-model:open="copyOpen" :project-id="project.id" :title="project.title" />
    </section>
    <ConfidentialityChanges v-if="project && owner" :project-id="project.id" />
</template>
