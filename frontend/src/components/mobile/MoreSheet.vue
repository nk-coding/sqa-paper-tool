<script setup lang="ts">
/**
 * More (ADR 7 §1): the project's places that have no tab, as rows in a sheet — Sources, Verify
 * claims, Files (read-only), Git & history, Share & members — then the project settings, the
 * settings and the account (both settings open over the current screen, `?projectSettings=` /
 * `?settings=`). What the viewer may not see is left out, as in the rail.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import type { RouteLocationRaw } from "vue-router";
import { CircleUser } from "@lucide/vue";
import { PROJECT_SETTINGS_ENTRY, SETTINGS_ENTRY, sectionById, visibleSections, type SectionId } from "@/components/layout/nav";
import {
    PROJECT_SETTINGS_QUERY, PROJECT_SETTINGS_SECTIONS, SETTINGS_QUERY, SETTINGS_SECTIONS, useQueryDialog,
} from "@/components/settings/dialogQuery";
import { Sheet } from "@/components/ui/sheet";
import SheetRows, { type SheetRow } from "./SheetRows.vue";
import type { Viewer } from "./tabs";

const props = defineProps<{ viewer: Viewer; routeFor: (section: SectionId) => RouteLocationRaw; signedIn: boolean }>();
const open = defineModel<boolean>("open", { default: false });
const { t } = useI18n();
const settings = useQueryDialog(SETTINGS_QUERY, () => SETTINGS_SECTIONS);
const projectSettings = useQueryDialog(PROJECT_SETTINGS_QUERY, () => PROJECT_SETTINGS_SECTIONS);

const PLACES: SectionId[] = ["verify", "files", "history", "share", "sources"];
const rows = computed<SheetRow[]>(() => {
    const shown = new Set(visibleSections(props.viewer).map((s) => s.id));
    const places = PLACES.filter((id) => shown.has(id)).map((id) => {
        const s = sectionById(id);
        return { id, icon: s.icon, label: id === "files" ? t("mobile.more.files") : t(s.label), to: props.routeFor(id) };
    });
    const member = !props.viewer.guest;
    return [
        ...places,
        ...(member ? [{ id: "project-settings", icon: PROJECT_SETTINGS_ENTRY.icon, label: t(PROJECT_SETTINGS_ENTRY.label), to: projectSettings.link() }] : []),
        { id: "settings", icon: SETTINGS_ENTRY.icon, label: t("mobile.more.settings"), to: settings.link("appearance") },
        ...(props.signedIn ? [{ id: "account", icon: CircleUser, label: t("mobile.more.account"), to: settings.link("account") }] : []),
    ];
});
</script>

<template>
    <Sheet v-model:open="open" :title="t('mobile.more.title')">
        <SheetRows :rows="rows" name="more" data-more-sheet @chosen="open = false" />
    </Sheet>
</template>
