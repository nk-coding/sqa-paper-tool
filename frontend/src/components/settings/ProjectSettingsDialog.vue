<script setup lang="ts">
/**
 * A project's settings (decision 2026-12-11: a dialog, not a page): General (title, copy),
 * Manuscript (engine, main file, auto-compile, spell check — or adding one), Review (the four-eyes
 * rule, owner only), Notifications (the member's own watch level, ADR 6), Agent tokens (create with the secret shown once, list, revoke, call log; owners
 * also the lifetime excerpt budgets of confidential papers, ExcerptBudgets), Export (owners: the whole
 * project to one file, ADR 8, ProjectExportSettings), Archive and delete
 * (editors; archiving automatically after days without activity: the owner). Opened by the
 * gear of the project rail over the current section, addressed by `?projectSettings=<section>`
 * (dialogQuery.ts). Lives inside the project shell (needs PROJECT_SHELL); never for guests.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Archive, Bell, FileCode2, KeyRound, PackageOpen, ShieldCheck, SlidersHorizontal } from "@lucide/vue";
import { useProjectShell } from "@/components/layout/projectShell";
import ExcerptBudgets from "./ExcerptBudgets.vue";
import ManuscriptSettings from "./ManuscriptSettings.vue";
import ProjectDangerZone from "./ProjectDangerZone.vue";
import ProjectExportSettings from "./ProjectExportSettings.vue";
import ProjectGeneralSettings from "./ProjectGeneralSettings.vue";
import ProjectNotifySettings from "./ProjectNotifySettings.vue";
import ReviewRuleSettings from "./ReviewRuleSettings.vue";
import SettingsFrame from "./SettingsFrame.vue";
import TokensPanel from "./TokensPanel.vue";
import { PROJECT_SETTINGS_QUERY, useQueryDialog, type FrameSection, type ProjectSettingsSection } from "./dialogQuery";

const { t } = useI18n();
const shell = useProjectShell()!;
const project = computed(() => shell.project.value);

const sections = computed<FrameSection<ProjectSettingsSection>[]>(() => [
    { id: "general", label: t("editor.settings.general"), icon: SlidersHorizontal },
    { id: "manuscript", label: t("editor.settings.manuscript"), icon: FileCode2 },
    { id: "review", label: t("editor.settings.review"), icon: ShieldCheck },
    { id: "notifications", label: t("notifications.project.title"), icon: Bell },
    { id: "tokens", label: t("settings.tokens.title"), icon: KeyRound },
    ...(shell.role.value === "owner" && !shell.guest
        ? [{ id: "export" as const, label: t("editor.archive.exportSection"), icon: PackageOpen }] : []),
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
        <template #review><ReviewRuleSettings /></template>
        <template #notifications><ProjectNotifySettings /></template>
        <template #tokens>
            <div class="space-y-6">
                <TokensPanel :project="project" :can-create="shell.canEdit.value" />
                <ExcerptBudgets v-if="shell.role.value === 'owner'" :project-id="project.id" />
            </div>
        </template>
        <template #export><ProjectExportSettings /></template>
        <template #danger><ProjectDangerZone /></template>
    </SettingsFrame>
</template>
