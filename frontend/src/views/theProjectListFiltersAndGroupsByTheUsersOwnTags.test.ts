import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { TooltipProvider } from "reka-ui";
import { defineComponent, h } from "vue";
import { createI18n } from "vue-i18n";
import { createMemoryHistory, createRouter } from "vue-router";
import { messages } from "@/i18n";
import type { ProjectTag } from "@/lib/projectTags";
import { STORAGE_KEYS } from "@/lib/storageKeys";
import { useAuthStore } from "@/stores/auth";

/**
 * The project list with the user's personal tags (docs/develop/data-model.md): pills on the rows,
 * filter chips in the header (every selected tag), the selection remembered per user, "group by tag"
 * with collapsible groups — and the list keeps its keyboard (one tab stop, ↑/↓ through headers and
 * rows, Enter on a group header folds it).
 */
const thesis: ProjectTag = { id: "t1", name: "Thesis", colour: "blue" };
const review: ProjectTag = { id: "t2", name: "Review", colour: "green" };
const project = (id: string, title: string, tags: ProjectTag[]) => ({
    id, slug: id, title, role: "owner", owner: { id: "ada", display_name: "Ada" }, updated_at: "2026-12-01T10:00:00Z",
    archived: false, tags,
});
const state = vi.hoisted(() => ({ projects: [] as unknown[], tags: [] as unknown[] }));
vi.mock("@/lib/writing/api", () => ({
    projectsApi: { list: async () => state.projects, invitations: async () => [] },
    tagsApi: { list: async () => state.tags },
}));

let wrapper: VueWrapper | null = null;
beforeEach(() => {
    localStorage.clear();
    state.projects = [project("a", "Alpha", [review, thesis]), project("b", "Beta", [thesis]), project("c", "Gamma", [])];
    state.tags = [{ ...review, projects: 1 }, { ...thesis, projects: 2 }];
});
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
});

async function open(userId = "ada") {
    const pinia = createPinia();
    setActivePinia(pinia);
    useAuthStore().me = { id: userId, username: userId, display_name: userId, role: "member" } as never;
    const router = createRouter({ history: createMemoryHistory(), routes: [
        { path: "/", name: "projects", component: { template: "<div />" } },
        { path: "/p/:projectId", name: "project", component: { template: "<div />" } },
    ] });
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const ProjectsView = (await import("./ProjectsView.vue")).default;
    const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(ProjectsView)));
    wrapper = mount(Host, { global: { plugins: [router, i18n, pinia] }, attachTo: document.body });
    await flushPromises();
    return wrapper;
}
const titles = (w: VueWrapper) => w.findAll("[data-project]").map((r) => r.attributes("data-project"));

describe("the project list with personal tags", () => {
    it("shows the tags as pills and filters by every selected tag, remembered per user", async () => {
        const w = await open();
        expect(w.get("[data-project=Alpha]").findAll("[data-tag-pill]").map((p) => p.text())).toEqual(["Review", "Thesis"]);
        await w.get("[data-tag-chip=Thesis]").trigger("click");
        expect(titles(w)).toEqual(["Alpha", "Beta"]);
        await w.get("[data-tag-chip=Review]").trigger("click");
        expect(titles(w)).toEqual(["Alpha"]);
        expect(JSON.parse(localStorage.getItem(`${STORAGE_KEYS.projectTagViewPrefix}ada`)!).selected).toEqual(["t1", "t2"]);

        wrapper!.unmount();
        const other = await open("bob");
        expect(titles(other)).toEqual(["Alpha", "Beta", "Gamma"]);
    });

    it("groups by tag with the untagged last and keeps the row keys", async () => {
        const w = await open();
        await w.get("[data-testid=group-by-tag]").trigger("click");
        expect(w.findAll("[data-group]").map((g) => g.attributes("data-group"))).toEqual(["t2", "t1", "untagged"]);
        expect(titles(w)).toEqual(["Alpha", "Alpha", "Beta", "Gamma"]);

        const header = w.get("[data-group=t2] [data-row-main]");
        (header.element as HTMLElement).focus();
        await header.trigger("keydown", { key: "ArrowDown" });
        expect(document.activeElement?.closest("[data-project]")?.getAttribute("data-project")).toBe("Alpha");
        await header.trigger("keydown", { key: "Enter" });
        await flushPromises();
        expect(titles(w)).toEqual(["Alpha", "Beta", "Gamma"]);
        expect(header.attributes("aria-expanded")).toBe("false");
    });
});
