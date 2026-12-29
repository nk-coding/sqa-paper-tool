<script setup lang="ts">
/**
 * The global settings (decision 2026-12-11: a dialog, not a page): Account (user, display name,
 * password), Notifications (mail and Rocket.Chat delivery, ADR 6), Appearance (theme, language), Git access
 * (the person's own git tokens and the browser sign-in setup, ADR 13), Agent tokens (the user's tokens in all projects, read
 * only), About (version, open-source licences). Opened by the settings gear of either rail over whatever page is shown, addressed by
 * `?settings=<section>` (dialogQuery.ts). Mounted once in App.vue; share-link guests (no account)
 * get Appearance and About only.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Bell, GitBranch, Info, KeyRound, Palette, UserRound } from "@lucide/vue";
import { useAuthStore } from "@/stores/auth";
import AboutSettings from "./AboutSettings.vue";
import AccountSettings from "./AccountSettings.vue";
import AppearanceSettings from "./AppearanceSettings.vue";
import GitAccessSettings from "./GitAccessSettings.vue";
import NotifyChannelsSettings from "./NotifyChannelsSettings.vue";
import SettingsFrame from "./SettingsFrame.vue";
import TokensOverview from "./TokensOverview.vue";
import { SETTINGS_QUERY, useQueryDialog, type FrameSection, type SettingsSection } from "./dialogQuery";

const { t } = useI18n();
const auth = useAuthStore();

const sections = computed<FrameSection<SettingsSection>[]>(() => {
    const appearance: FrameSection<SettingsSection> = { id: "appearance", label: t("settings.sections.appearance"), icon: Palette };
    const about: FrameSection<SettingsSection> = { id: "about", label: t("settings.sections.about"), icon: Info };
    if (!auth.me) return [appearance, about];
    return [
        { id: "account", label: t("settings.sections.account"), icon: UserRound },
        { id: "notifications", label: t("settings.sections.notifications"), icon: Bell },
        appearance,
        { id: "git", label: t("settings.sections.git"), icon: GitBranch },
        { id: "tokens", label: t("settings.sections.tokens"), icon: KeyRound },
        about,
    ];
});
const { open, section } = useQueryDialog(SETTINGS_QUERY, () => sections.value.map((s) => s.id));
</script>

<template>
    <SettingsFrame
        v-model:open="open"
        v-model:section="section"
        :title="t('settings.title')"
        :description="t('settings.description')"
        :sections="sections"
        testid="settings-dialog"
    >
        <template #account><AccountSettings /></template>
        <template #notifications><NotifyChannelsSettings /></template>
        <template #appearance><AppearanceSettings /></template>
        <template #git><GitAccessSettings /></template>
        <template #tokens><TokensOverview /></template>
        <template #about><AboutSettings /></template>
    </SettingsFrame>
</template>
