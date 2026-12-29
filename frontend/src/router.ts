import { createRouter, createWebHistory, type RouteRecordRaw } from "vue-router";
import { BASE_PATH } from "@/lib/basePath";
import { defineComponent } from "vue";
import { onUnauthorized } from "@/lib/api";
import { i18n } from "@/i18n";
import { areaOf, type SectionId } from "@/components/layout/nav";
import { PROJECT_SETTINGS_QUERY, SETTINGS_QUERY, withDialog } from "@/components/settings/dialogQuery";
import { useAuthStore } from "@/stores/auth";

declare module "vue-router" {
    interface RouteMeta {
        public?: boolean;
        admin?: boolean;
        /** Inside the project shell: the rail item the page belongs to. */
        section?: SectionId;
        /** The project shell draws its own rail (the project's activity bar). */
        shell?: boolean;
        /** A window of its own (the manuscript PDF, git's sign-in): no rail, it names its tab itself. */
        detached?: boolean;
    }
}

/** Route of a section whose content is a side panel: the shell itself draws the editor beside it. */
const PanelRoute = defineComponent({ name: "PanelRoute", render: () => null });

const shell = () => import("@/views/ProjectShellView.vue");
const pdfWindow = () => import("@/views/PdfWindowView.vue");
const related = () => import("@/views/project/RelatedWorkView.vue");
const paper = () => import("@/views/project/RelatedPaperView.vue");
const sources = () => import("@/views/project/SourcesView.vue");
const source = () => import("@/views/project/SourceView.vue");
const claims = () => import("@/views/project/VerifyView.vue");

/** Child routes of the project shell; guests of a share link get a subset. */
function projectChildren(prefix: "project" | "shared"): RouteRecordRaw[] {
    const guest = prefix === "shared";
    const rows: RouteRecordRaw[] = [
        { path: "", name: prefix, component: PanelRoute },
        { path: "files", name: `${prefix}-files`, component: PanelRoute, meta: { section: "files" } },
        { path: "search", name: `${prefix}-search`, component: PanelRoute, meta: { section: "search" } },
        // The Review panel of the rail (ADR 11); on a phone the Review tab (ADR 7).
        { path: "review", name: `${prefix}-review`, component: PanelRoute, meta: { section: "review" } },
        // The Literature overview's former tabs: Claims lives in the Claims area now; References was
        // folded into the editor's Problems panel (unresolved citations), so it leads to the editor.
        {
            path: "related", name: `${prefix}-related`, component: related, props: true, meta: { section: "related" },
            beforeEnter: (to) => {
                if (to.query.tab === "claims") return { name: `${prefix}-verify`, params: to.params };
                if (to.query.tab === "references") return { name: prefix, params: to.params };
                return true;
            },
        },
        { path: "related/:paperId", name: `${prefix}-paper`, component: paper, props: true, meta: { section: "related" } },
        { path: "sources", name: `${prefix}-sources`, component: sources, meta: { section: "sources" } },
        { path: "sources/:sourceKey", name: `${prefix}-source`, component: source, props: true, meta: { section: "sources" } },
        // The Claims area (section id `verify`, docs/guide/verifying-claims.md); guests read it.
        { path: "claims", name: `${prefix}-verify`, component: claims, meta: { section: "verify" } },
        { path: "verify", redirect: (to) => ({ name: `${prefix}-verify`, params: to.params, query: to.query }) },
    ];
    if (guest) return rows;
    return [
        ...rows,
        { path: "chat/:chatId?", name: "project-chat", component: () => import("@/views/project/ProjectChatView.vue"), props: true, meta: { section: "chat" } },
        { path: "reports/:reportId", name: "project-report", component: () => import("@/views/project/ProjectReportView.vue"), props: true, meta: { section: "chat" } },
        { path: "history", name: "project-history", component: PanelRoute, meta: { section: "history" } },
        { path: "share", name: "project-share", component: PanelRoute, meta: { section: "share" } },
        // The project settings are a dialog over the project (decision 2026-12-11); the old page's address opens it.
        {
            path: "settings/:section?",
            redirect: (to) => ({
                name: "project",
                params: { projectId: to.params.projectId },
                query: withDialog(to.query, PROJECT_SETTINGS_QUERY, String(to.params.section || "general")),
            }),
        },
    ];
}

/** Areas of the global library era (before 2026-12-11): they live inside projects now. */
const LEGACY = ["/collections/:rest(.*)*", "/wanted", "/chat/:rest(.*)*", "/reports/:rest(.*)*", "/w"];

export const router = createRouter({
    history: createWebHistory(BASE_PATH || "/"),
    routes: [
        { path: "/login", name: "login", component: () => import("@/views/LoginView.vue"), meta: { public: true } },
        { path: "/", name: "projects", component: () => import("@/views/ProjectsView.vue") },
        // A git credential helper asks for access (ADR 13). Not below /git/, which nginx hands to the backend.
        { path: "/authorize-git", name: "authorize-git", component: () => import("@/views/AuthorizeGitView.vue"), meta: { detached: true } },
        // The manuscript PDF in a window of its own (docs/develop/pdf-window.md), for members and guests.
        { path: "/p/:projectId/pdf", name: "project-pdf-window", component: pdfWindow, props: true, meta: { detached: true } },
        {
            path: "/s/:token/pdf", name: "shared-pdf-window", component: pdfWindow,
            props: (r) => ({ shareToken: r.params.token }), meta: { public: true, detached: true },
        },
        {
            path: "/p/:projectId", component: shell, props: true, meta: { shell: true },
            children: projectChildren("project"),
        },
        {
            path: "/s/:token", component: shell, props: (r) => ({ shareToken: r.params.token }), meta: { public: true, shell: true },
            children: projectChildren("shared"),
        },
        // The settings are a dialog over the current page (decision 2026-12-11); the old page's address opens it.
        { path: "/settings/:section?", redirect: (to) => settingsRedirect(String(to.params.section || "account")) },
        { path: "/admin/users", name: "admin-users", component: () => import("@/views/AdminUsersView.vue"), meta: { admin: true } },
        { path: "/admin/projects", name: "admin-projects", component: () => import("@/views/AdminProjectsView.vue"), meta: { admin: true } },
        { path: "/w/:projectId/:rest(.*)*", redirect: (to) => ({ name: "project-files", params: { projectId: to.params.projectId } }) },
        ...LEGACY.map((path) => ({ path, redirect: "/" })),
        { path: "/:pathMatch(.*)*", redirect: "/" },
    ],
});

/** `/settings[/<section>]`: the page shown so far (the project list on a fresh load) with the settings dialog open. */
function settingsRedirect(section: string) {
    const here = router.currentRoute.value;
    const stay = here.matched.length > 0 && !here.meta.public;
    return { path: stay ? here.path : "/", query: withDialog(stay ? here.query : {}, SETTINGS_QUERY, section) };
}

router.beforeEach(async (to) => {
    const auth = useAuthStore();
    const me = await auth.load().catch(() => null);
    if (to.meta.public) return me && to.name === "login" ? { name: "projects" } : true;
    if (!me) return { name: "login", query: { next: to.fullPath } };
    if (to.meta.admin && me.role !== "admin") return { name: "projects" };
    return true;
});

router.afterEach((to) => {
    if (to.meta.shell || to.meta.detached) return; // the project shell (and the PDF window) name the tab after the project
    const area = areaOf(to.path);
    document.title = area ? i18n.global.t(area.label) : "";
});

onUnauthorized(() => {
    useAuthStore().forget();
    const here = router.currentRoute.value;
    if (here.name !== "login") void router.push({ name: "login", query: { next: here.fullPath } });
});
