<script setup lang="ts">
/**
 * The admin area's pages (users, projects) as floating pill tabs in the slim header (`ui/tabs/pill.ts`);
 * each is a link, the current page's pill is active.
 */
import { useI18n } from "vue-i18n";
import { RouterLink, useRoute } from "vue-router";
import { TAB_PILL, TAB_STRIP } from "@/components/ui/tabs/pill";

const { t } = useI18n();
const route = useRoute();
const pages = [
    { name: "admin-users", label: "settings.admin.tabs.users" },
    { name: "admin-projects", label: "settings.admin.tabs.projects" },
] as const;
</script>

<template>
    <nav :class="TAB_STRIP" :aria-label="t('shell.nav.admin')">
        <RouterLink
            v-for="page in pages"
            :key="page.name"
            :to="{ name: page.name }"
            :class="TAB_PILL"
            :data-state="route.name === page.name ? 'active' : 'inactive'"
            :aria-current="route.name === page.name ? 'page' : undefined"
        >{{ t(page.label) }}</RouterLink>
    </nav>
</template>
