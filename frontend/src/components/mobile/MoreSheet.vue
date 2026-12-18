<script setup lang="ts">
/**
 * More (ADR 7 §1): the project's places that have no tab, as rows in a sheet — Sources, Verify
 * claims, Files (read-only), Git & history, Share & members — then the project settings, the
 * settings and the account (both settings open over the current screen, `?projectSettings=` /
 * `?settings=`). What the viewer may not see is left out, as in the rail.
 */
import { computed, type Component } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, type RouteLocationRaw } from "vue-router";
import { ChevronRight, CircleUser } from "@lucide/vue";
import { PROJECT_SETTINGS_ENTRY, SETTINGS_ENTRY, sectionById, visibleSections, type SectionId } from "@/components/layout/nav";
import {
    PROJECT_SETTINGS_QUERY, PROJECT_SETTINGS_SECTIONS, SETTINGS_QUERY, SETTINGS_SECTIONS, useQueryDialog,
} from "@/components/settings/dialogQuery";
import { Sheet } from "@/components/ui/sheet";
import type { Viewer } from "./tabs";

const props = defineProps<{ viewer: Viewer; routeFor: (section: SectionId) => RouteLocationRaw; signedIn: boolean }>();
const open = defineModel<boolean>("open", { default: false });
const { t } = useI18n();
const settings = useQueryDialog(SETTINGS_QUERY, () => SETTINGS_SECTIONS);
const projectSettings = useQueryDialog(PROJECT_SETTINGS_QUERY, () => PROJECT_SETTINGS_SECTIONS);

const PLACES: SectionId[] = ["sources", "verify", "files", "history", "share"];
interface Row {
    id: string;
    icon: Component;
    label: string;
    to: RouteLocationRaw;
}
const rows = computed<Row[]>(() => {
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
        <ul class="divide-y divide-border/60 pb-2" data-more-sheet>
            <li v-for="r in rows" :key="r.id">
                <RouterLink v-slot="{ href, navigate }" :to="r.to" custom>
                    <a
                        :href="href"
                        class="flex min-h-12 items-center gap-3 px-4 text-[15px] outline-none focus-visible:bg-accent"
                        :data-more="r.id"
                        @click="(e) => { open = false; navigate(e); }"
                    >
                        <component :is="r.icon" class="size-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                        <span class="min-w-0 flex-1 truncate">{{ r.label }}</span>
                        <ChevronRight class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                    </a>
                </RouterLink>
            </li>
        </ul>
    </Sheet>
</template>
