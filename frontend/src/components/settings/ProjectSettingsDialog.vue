<script setup lang="ts">
/**
 * A project's settings (decision 2026-12-11: a dialog, not a page): General (title, copy),
 * Manuscript (engine, main file, auto-compile, spell check — or adding one), Agent tokens (create
 * with the secret shown once, list, revoke, call log), Archive and delete (editors). Opened by the
 * gear of the project rail over the current section, addressed by `?projectSettings=<section>`
 * (dialogQuery.ts). Lives inside the project shell (needs PROJECT_SHELL); never for guests.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Archive, FileCode2, KeyRound, SlidersHorizontal } from "@lucide/vue";
import { useProjectShell } from "@/components/layout/projectShell";
import ManuscriptSettings from "./ManuscriptSettings.vue";
import ProjectDangerZone from "./ProjectDangerZone.vue";
import ProjectGeneralSettings from "./ProjectGeneralSettings.vue";
import SettingsFrame from "./SettingsFrame.vue";
import TokensPanel from "./TokensPanel.vue";
import { PROJECT_SETTINGS_QUERY, useQueryDialog, type FrameSection, type ProjectSettingsSection } from "./dialogQuery";

const { t } = useI18n();
const shell = useProjectShell()!;
const project = computed(() => shell.project.value);

const sections = computed<FrameSection<ProjectSettingsSection>[]>(() => [
    { id: "general", label: t("editor.settings.general"), icon: SlidersHorizontal },
    { id: "manuscript", label: t("editor.settings.manuscript"), icon: FileCode2 },
    { id: "tokens", label: t("settings.tokens.title"), icon: KeyRound },
    ...(shell.canEdit.value ? [{ id: "danger" as const, label: t("editor.settings.danger"), icon: Archive }] : []),
]);
const { open, section } = useQueryDialog(PROJECT_SETTINGS_QUERY, () => sections.value.map((s) => s.id));
</script>

<template>
    <SettingsFrame
        v-if="project"
        v-model:open="open"
        v-model:section="section"
        :title="t('shell.project.settings')"
        :description="project.title"
        :sections="sections"
        testid="project-settings-dialog"
    >
        <template #general><ProjectGeneralSettings /></template>
        <template #manuscript><ManuscriptSettings /></template>
        <template #tokens><TokensPanel :project-id="project.id" :can-create="shell.canEdit.value" /></template>
        <template #danger><ProjectDangerZone /></template>
    </SettingsFrame>
</template>
