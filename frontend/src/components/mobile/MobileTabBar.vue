<script setup lang="ts">
/**
 * The bottom tab bar of a project on a phone (ADR 7 §1, tabs.ts): icons only, like the rail — each tab
 * names itself to screen readers (aria-label) and shows its name on a long press (its tooltip,
 * ui/tooltip/TooltipTrigger.vue), never as text. Slim, like Note's bottom navigation: a 48 px bar
 * above the safe area, 20 px icons, each tab a 44 px target whose active one is marked by a small pill
 * behind its icon (its background only); an unread badge on Review. More opens its sheet instead of a
 * route. On the desk.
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
/** The 44 px target, transparent; the pill inside it is what shows. */
const TARGET = "group flex h-11 w-full items-center justify-center outline-none";
const pill = (on: boolean) => [
    "relative flex h-8 w-12 items-center justify-center rounded-lg group-focus-visible:ring-3 group-focus-visible:ring-ring/50",
    on ? "bg-sidebar-accent text-foreground" : "text-muted-foreground",
];
</script>

<template>
    <nav
        class="grid shrink-0 bg-desk px-1.5 pt-0.5 pb-[max(0.125rem,env(safe-area-inset-bottom))]"
        :style="{ gridTemplateColumns: `repeat(${tabs.length}, minmax(0, 1fr))` }"
        :aria-label="t('mobile.tabs.label')"
        data-mobile-tabs
    >
        <TooltipHint v-for="tab in tabs" :key="tab.id" :text="name(tab)">
            <button
                v-if="tab.id === 'more'"
                type="button"
                :class="TARGET"
                :aria-label="name(tab)"
                aria-haspopup="dialog"
                :aria-expanded="moreOpen"
                :data-mobile-tab="tab.id"
                @click="emit('more')"
            >
                <span :class="pill(moreOpen || active === 'more')">
                    <component :is="tab.icon" class="size-5" :stroke-width="active === tab.id ? 2 : 1.75" aria-hidden="true" />
                </span>
            </button>
            <RouterLink v-else v-slot="{ href, navigate }" :to="routeFor(tab.id)" custom>
                <a
                    :href="href"
                    :class="TARGET"
                    :aria-label="name(tab)"
                    :aria-current="active === tab.id ? 'page' : undefined"
                    :data-mobile-tab="tab.id"
                    @click="navigate"
                >
                    <span :class="pill(active === tab.id)">
                        <component :is="tab.icon" class="size-5" :stroke-width="active === tab.id ? 2 : 1.75" aria-hidden="true" />
                        <span
                            v-if="tab.id === 'review' && reviewUnread"
                            class="absolute -top-1 left-[calc(50%+0.25rem)] flex h-4 min-w-4 items-center justify-center rounded-full bg-primary px-1 text-[10px] leading-none font-semibold text-primary-foreground tabular-nums"
                            aria-hidden="true"
                            data-tab-badge
                        >{{ reviewUnread > 99 ? "99+" : reviewUnread }}</span>
                    </span>
                </a>
            </RouterLink>
        </TooltipHint>
    </nav>
</template>
