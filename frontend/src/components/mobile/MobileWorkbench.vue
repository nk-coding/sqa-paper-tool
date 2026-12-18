<script setup lang="ts">
/**
 * One open project on a phone (ADR 7, docs/develop/architecture.md "Mobile shell"): the screen of the
 * current route above the bottom tab bar (PDF · Review · Literature · Chat · More), instead of the
 * desktop workbench's rail, side panels and editor. Same session, routes, stores and deep links
 * (ProjectShellView picks the shell); only the shell and the panels differ (tabs.ts). Provides the
 * same contexts as the desktop workbench (EDITOR_SESSION, EDITOR_CTX, PROJECT_SHELL), so views and
 * panel contents written for the desktop work here.
 *
 * The tab bar hides while a text field has the focus (the keyboard is up). The review item sheet is
 * mounted once for every screen (a thread opens over the PDF, the Review list or the chat).
 */
import { computed, defineAsyncComponent, provide, ref, watch, type Component } from "vue";
import { useI18n } from "vue-i18n";
import { RouterView, useRoute, useRouter } from "vue-router";
import { EDITOR_CTX } from "@/components/editor/context";
import { EDITOR_SESSION } from "@/components/editor/shell/inject";
import type { EditorSession } from "@/components/editor/shell/session";
import { createProjectShell, PROJECT_SHELL } from "@/components/layout/projectShell";
import UnflagConfirmDialog from "@/components/confidential/UnflagConfirmDialog.vue";
import ProjectSettingsDialog from "@/components/settings/ProjectSettingsDialog.vue";
import { sectionById, type SectionId } from "@/components/layout/nav";
import { reviewMargin } from "@/lib/annotations/margin";
import { useNotificationsStore } from "@/stores/notifications";
import { useAuthStore } from "@/stores/auth";
import MobileScreen from "./MobileScreen.vue";
import MobileTabBar from "./MobileTabBar.vue";
import MoreSheet from "./MoreSheet.vue";
import { useKeyboardOpen } from "./keyboard";
import ReviewItemSheet from "./review/ReviewItemSheet.vue";
import { mobileRedirect, screenOf, screenRoute, tabOf, visibleTabs, type MobileScreen as Screen, type MobileTab, type Viewer } from "./tabs";

const props = defineProps<{ session: EditorSession; shareToken: string | null }>();
const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const notifications = useNotificationsStore();
const s = props.session;
const guest = !!props.shareToken;
const none = computed(() => false);
provide(EDITOR_SESSION, s);
provide(EDITOR_CTX, s.ctx);
provide(PROJECT_SHELL, createProjectShell(s, props.shareToken, { side: none, right: none }));
reviewMargin.bind(s.ctx.projectId);

/** The tabs' own screens; the others show their desktop view or panel in a phone frame (MobileScreen). */
const SCREENS: Partial<Record<Screen, Component>> = {
    home: defineAsyncComponent(() => import("./pdf/MobilePdfTab.vue")),
    review: defineAsyncComponent(() => import("./review/ReviewTab.vue")),
    paper: defineAsyncComponent(() => import("./literature/MobilePaperReader.vue")),
    chat: defineAsyncComponent(() => import("./chat/MobileChat.vue")),
    verify: defineAsyncComponent(() => import("./verify/MobileVerify.vue")),
    files: defineAsyncComponent(() => import("./files/MobileFiles.vue")),
};

const viewer = computed<Viewer>(() => ({ guest, manuscript: s.manuscript.value }));
const base = guest ? { token: props.shareToken! } : { projectId: s.ctx.projectId };
const screen = computed(() => screenOf(route.name));
const tabs = computed(() => visibleTabs(viewer.value));
const active = computed<MobileTab>(() => tabOf(screen.value));
const routeFor = (tab: MobileTab) =>
    screenRoute(({ pdf: "home", review: "review", literature: "related", chat: "chat", more: "home" } as const)[tab], base);
const sectionRoute = (id: SectionId) => screenRoute(id as Screen, base);

// A route this phone shows elsewhere (tabs.ts): replaced once the project is known, keeping the query.
watch([() => s.project.value, screen], ([p, sc]) => {
    const to = p ? mobileRedirect(sc, route.query, viewer.value) : null;
    if (to) void router.replace(screenRoute(to, base, route.query));
}, { immediate: true });

// The tab is named after the screen and the project (no product name), as on the desktop.
const screenLabel = computed(() => {
    const sc = screen.value;
    if (sc === "home") return t("mobile.tabs.pdf");
    if (sc === "review") return t("mobile.tabs.review");
    return sc === "paper" ? t("shell.project.related") : sc === "report" ? t("shell.project.chat") : t(sectionById(sc as SectionId).label);
});
watch([() => s.ctx.title.value, screenLabel], ([title, label]) => (document.title = [label, title].filter(Boolean).join(" · ")), { immediate: true });

const more = ref(false);
const keyboard = useKeyboardOpen();
const REVIEW_TARGETS = new Set(["thread", "suggestion", "claim"]);
const reviewUnread = computed(() =>
    notifications.items.filter((n) => !n.read_at && n.project.id === s.ctx.projectId && REVIEW_TARGETS.has(n.target.type)).length,
);
</script>

<template>
    <div class="flex h-full min-h-0 w-full flex-col bg-desk" data-mobile-shell>
        <component :is="SCREENS[screen]" v-if="SCREENS[screen]" />
        <MobileScreen v-else :screen="screen" :title="screenLabel">
            <RouterView />
        </MobileScreen>
        <MobileTabBar
            v-show="!keyboard"
            :tabs="tabs"
            :active="active"
            :route-for="routeFor"
            :review-unread="reviewUnread"
            :more-open="more"
            @more="more = true"
        />
        <MoreSheet v-model:open="more" :viewer="viewer" :route-for="sectionRoute" :signed-in="!!auth.me" />
        <ReviewItemSheet v-if="s.manuscript.value" />
        <ProjectSettingsDialog v-if="!guest" />
        <UnflagConfirmDialog v-if="!guest" />
    </div>
</template>
