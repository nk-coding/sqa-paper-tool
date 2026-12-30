import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { TooltipProvider } from "reka-ui";
import { defineComponent, h } from "vue";
import { createI18n } from "vue-i18n";
import { createMemoryHistory, createRouter } from "vue-router";
import ProjectRowMenu from "@/components/editor/shell/ProjectRowMenu.vue";
import { messages } from "@/i18n";
import { useAuthStore } from "@/stores/auth";
import ProjectsView from "./ProjectsView.vue";

/** Deleting a project takes its row away before the server has answered; a refusal brings it back with the error. */
const project = (id: string, title: string) => ({
    id, slug: id, title, role: "owner", owner: { id: "ada", display_name: "Ada" }, updated_at: "2026-12-01T10:00:00Z",
    archived: false, tags: [],
});
const state = vi.hoisted(() => ({ projects: [] as { id: string }[], answer: null as null | { ok: () => void; fail: (e: Error) => void } }));
vi.mock("@/lib/writing/api", () => ({
    projectsApi: {
        list: async () => state.projects,
        invitations: async () => [],
        remove: () => new Promise<void>((ok, fail) => (state.answer = { ok, fail })),
    },
    tagsApi: { list: async () => [] },
}));

let wrapper: VueWrapper | null = null;
beforeEach(() => {
    localStorage.clear();
    state.projects = [project("a", "Alpha"), project("b", "Beta")];
});
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
});

async function open() {
    const pinia = createPinia();
    setActivePinia(pinia);
    useAuthStore().me = { id: "ada", username: "ada", display_name: "Ada", role: "member" } as never;
    const router = createRouter({ history: createMemoryHistory(), routes: [
        { path: "/", name: "projects", component: { template: "<div />" } },
        { path: "/p/:projectId", name: "project", component: { template: "<div />" } },
    ] });
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(ProjectsView)));
    wrapper = mount(Host, { global: { plugins: [router, i18n, pinia] }, attachTo: document.body });
    await flushPromises();
    return wrapper;
}
const titles = (w: VueWrapper) => w.findAll("[data-project]").map((r) => r.attributes("data-project"));

describe("deleting a project from the list", () => {
    it("removes the row before the server answers", async () => {
        const w = await open();
        w.findAllComponents(ProjectRowMenu)[0].vm.$emit("act", "delete");
        await flushPromises();
        expect(titles(w)).toEqual(["Beta"]);
        state.projects = state.projects.filter((p) => p.id !== "a");
        state.answer!.ok();
        await flushPromises();
        expect(titles(w)).toEqual(["Beta"]);
    });

    it("brings the row back with the error when the server refuses", async () => {
        const w = await open();
        w.findAllComponents(ProjectRowMenu)[0].vm.$emit("act", "delete");
        await flushPromises();
        state.answer!.fail(new Error("busy, try again"));
        await flushPromises();
        expect(titles(w)).toEqual(["Alpha", "Beta"]);
        expect(w.text()).toContain("busy, try again");
    });
});
