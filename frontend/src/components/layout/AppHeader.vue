<script setup lang="ts">
/**
 * The slim header of a page, on the desk with no band: where the page belongs (the global area,
 * or inside a project shell the project's title — a link back when the page is below it), the
 * page's own title (`title` slot), a note, and the page's actions on the right. Navigation lives
 * in the rails (AppRail outside a project, ProjectRail inside). A fitting bar: actions given as
 * `BarItem`s go compact or into "…" when the window is narrow.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, useRoute, type RouteLocationRaw } from "vue-router";
import { BarMore, useFittingBar } from "./bar";
import { areaOf, defaultSection } from "./nav";
import { useProjectShell } from "./projectShell";
import { TOP_BAR } from "./topBar";
import { vTitlebarInset } from "./windowControls";

defineProps<{ note?: string }>();

const { t } = useI18n();
const route = useRoute();
const shell = useProjectShell();
const bar = ref<HTMLElement | null>(null);
useFittingBar(bar);

const crumb = computed<{ label: string; to: RouteLocationRaw; here: boolean } | null>(() => {
    if (shell) {
        const label = shell.project.value?.title ?? "";
        return label ? { label, to: shell.to(defaultSection(shell.manuscript.value)), here: false } : null;
    }
    const area = areaOf(route.path);
    return area ? { label: t(area.label), to: { name: area.route }, here: route.name === area.route } : null;
});
</script>

<template>
    <header ref="bar" v-titlebar-inset :class="[TOP_BAR, 'gap-3 px-2']" data-fitting-bar>
        <template v-if="crumb">
            <h1 v-if="crumb.here" class="shrink-0 text-sm font-semibold">{{ crumb.label }}</h1>
            <RouterLink
                v-else
                :to="crumb.to"
                class="max-w-[40vw] shrink-0 truncate rounded-md text-sm font-semibold text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
            >{{ crumb.label }}</RouterLink>
        </template>
        <slot name="title" />
        <p v-if="note" class="min-w-0 truncate text-[11px] text-muted-foreground tabular-nums">{{ note }}</p>

        <div class="ml-auto flex shrink-0 items-center gap-2">
            <slot name="actions" />
            <BarMore />
        </div>
    </header>
</template>
