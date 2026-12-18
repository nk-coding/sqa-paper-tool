<script setup lang="ts">
/**
 * The bottom tab bar of a project on a phone (ADR 7 §1, tabs.ts): icons only, like the rail — each tab
 * names itself to screen readers (aria-label) and shows its name on a long press (its tooltip,
 * ui/tooltip/TooltipTrigger.vue), never as text. A 48 px target per tab, the active one marked by its background only; an unread badge on
 * Review. More opens its sheet instead of a route. On the desk, above the safe area.
 */
import { TooltipHint } from "@/components/ui/tooltip";
import { useI18n } from "vue-i18n";
import { RouterLink, type RouteLocationRaw } from "vue-router";
import type { MobileTab, TabDef } from "./tabs";

const props = defineProps<{
    tabs: readonly TabDef[];
    active: MobileTab;
    /** Where each tab but More leads. */
    routeFor: (tab: MobileTab) => RouteLocationRaw;
    /** Unread notifications about the project's review items (the badge on Review). */
    reviewUnread: number;
    moreOpen: boolean;
}>();
const emit = defineEmits<{ more: [] }>();
const { t } = useI18n();

function name(tab: TabDef): string {
    return tab.id === "review" && props.reviewUnread ? t("mobile.tabs.reviewUnread", { n: props.reviewUnread }) : t(tab.label);
}
const look = (on: boolean) => [
    "relative flex h-12 w-full items-center justify-center rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
    on ? "bg-sidebar-accent text-foreground" : "text-muted-foreground",
];
</script>

<template>
    <nav
        class="grid shrink-0 gap-1 bg-desk px-1.5 pt-1 pb-[max(0.25rem,env(safe-area-inset-bottom))]"
        :style="{ gridTemplateColumns: `repeat(${tabs.length}, minmax(0, 1fr))` }"
        :aria-label="t('mobile.tabs.label')"
        data-mobile-tabs
    >
        <TooltipHint v-for="tab in tabs" :key="tab.id" :text="name(tab)">
            <button
                v-if="tab.id === 'more'"
                type="button"
                :class="look(moreOpen || active === 'more')"
                :aria-label="name(tab)"
                aria-haspopup="dialog"
                :aria-expanded="moreOpen"
                :data-mobile-tab="tab.id"
                @click="emit('more')"
            >
                <component :is="tab.icon" class="size-6" :stroke-width="active === tab.id ? 2 : 1.75" aria-hidden="true" />
            </button>
            <RouterLink v-else v-slot="{ href, navigate }" :to="routeFor(tab.id)" custom>
                <a
                    :href="href"
                    :class="look(active === tab.id)"
                    :aria-label="name(tab)"
                    :aria-current="active === tab.id ? 'page' : undefined"
                    :data-mobile-tab="tab.id"
                    @click="navigate"
                >
                    <component :is="tab.icon" class="size-6" :stroke-width="active === tab.id ? 2 : 1.75" aria-hidden="true" />
                    <span
                        v-if="tab.id === 'review' && reviewUnread"
                        class="absolute top-1 left-[calc(50%+0.25rem)] flex h-4 min-w-4 items-center justify-center rounded-full bg-primary px-1 text-[10px] leading-none font-semibold text-primary-foreground tabular-nums"
                        aria-hidden="true"
                        data-tab-badge
                    >{{ reviewUnread > 99 ? "99+" : reviewUnread }}</span>
                </a>
            </RouterLink>
        </TooltipHint>
    </nav>
</template>
