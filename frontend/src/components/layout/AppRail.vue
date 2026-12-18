<script setup lang="ts">
/**
 * The app rail: navigation outside a project (docs/REORG.md §1), on the left of every signed-in
 * route except /login, guests' /s/:token and the project shell (which draws its own activity bar,
 * ProjectRail). It lies on the --desk like the rest of the chrome — no band, no border.
 *
 * Top: logo, Projects, Admin (admins). Bottom: the notifications bell (the inbox, ADR 6), the settings
 * gear (opens the settings dialog over the current page) and the account. Icons only — the name is a tooltip on hover/focus (decision
 * 2026-12-11: no text in the rail); language and theme live in the settings (Appearance).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";
import { SETTINGS_QUERY, SETTINGS_SECTIONS, useQueryDialog } from "@/components/settings/dialogQuery";
import NotificationBell from "@/components/notifications/NotificationBell.vue";
import { useAuthStore } from "@/stores/auth";
import RailItem from "./RailItem.vue";
import RailLogo from "./RailLogo.vue";
import UserMenu from "./UserMenu.vue";
import { ADMIN_AREA, PROJECTS_AREA, RAIL_FOOT, RAIL_LIST, RAIL_NAV, SETTINGS_ENTRY, inArea, type Area } from "./nav";

const { t } = useI18n();
const route = useRoute();
const auth = useAuthStore();
const settings = useQueryDialog(SETTINGS_QUERY, () => SETTINGS_SECTIONS);

const areas = computed<Area[]>(() => (auth.isAdmin ? [PROJECTS_AREA, ADMIN_AREA] : [PROJECTS_AREA]));
const active = (a: Area) => inArea(a, route.path);
</script>

<template>
    <nav :aria-label="t('shell.rail.label')" :class="RAIL_NAV" data-testid="app-rail">
        <RailLogo link />
        <ul :class="RAIL_LIST">
            <li v-for="a in areas" :key="a.id">
                <RailItem :icon="a.icon" :label="t(a.label)" :to="{ name: a.route }" :active="active(a)" :data-area="a.id" />
            </li>
        </ul>
        <div :class="RAIL_FOOT">
            <NotificationBell v-if="auth.me" />
            <RailItem :icon="SETTINGS_ENTRY.icon" :label="t(SETTINGS_ENTRY.label)" :to="settings.link()" :active="settings.open.value" data-rail="settings" />
            <UserMenu />
        </div>
    </nav>
</template>
