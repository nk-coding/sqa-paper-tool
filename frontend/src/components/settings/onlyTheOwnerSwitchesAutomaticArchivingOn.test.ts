import { afterEach, describe, expect, it } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { computed, ref } from "vue";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import { PROJECT_SHELL } from "@/components/layout/projectShell";
import type { Project, ProjectPatch, ProjectRole } from "@/lib/writing/types";

/**
 * Project settings → Archive and delete: automatic archiving is off by default and the owner's switch
 * (180 days to start); others see it read-only. The project tells when it will be archived.
 */
const base = {
    id: "p1", slug: "p1", title: "Thesis", owner: { id: "ada", display_name: "Ada" }, updated_at: "2026-12-01T10:00:00Z",
    archived: false, main_path: "main.tex", engine: "pdflatex", settings: {},
} as unknown as Project;

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
});

async function open(role: ProjectRole, extra: Partial<Project> = {}) {
    const project = ref<Project>({ ...base, role, ...extra });
    const patches: ProjectPatch[] = [];
    const session = { updateProject: async (p: ProjectPatch) => void patches.push(p), error: ref(null) };
    const shell = {
        project, role: computed(() => role), guest: false, canEdit: computed(() => role === "owner" || role === "editor"),
        session: ref(session),
    };
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const AutoArchiveSettings = (await import("./AutoArchiveSettings.vue")).default;
    wrapper = mount(AutoArchiveSettings, { global: { plugins: [i18n], provide: { [PROJECT_SHELL as symbol]: shell } }, attachTo: document.body });
    await flushPromises();
    return { w: wrapper, patches };
}

describe("automatic archiving in the project settings", () => {
    it("is off by default and the owner switches it on with 180 days", async () => {
        const { w, patches } = await open("owner");
        const toggle = w.get("[role=switch]");
        expect(toggle.attributes("aria-checked")).toBe("false");
        expect(toggle.attributes("disabled")).toBeUndefined();
        await toggle.trigger("click");
        await flushPromises();
        expect(patches).toEqual([{ auto_archive_days: 180 }]);
    });

    it("shows the owner when the project will be archived", async () => {
        const { w } = await open("owner", { auto_archive_days: 30, auto_archive_at: "2027-01-17T10:00:00Z" });
        expect(w.get("[role=switch]").attributes("aria-checked")).toBe("true");
        expect(w.get("[data-testid=auto-archive-status]").text()).toMatch(/^Will be archived on .*2027.* unless there is activity\.$/);
        expect(w.find("[data-testid=auto-archive-days]").exists()).toBe(true);
    });

    it("is read-only for an editor", async () => {
        const { w, patches } = await open("editor", { auto_archive_days: 30, auto_archive_at: "2027-01-17T10:00:00Z" });
        expect(w.get("[role=switch]").attributes("disabled")).toBeDefined();
        expect(w.find("[data-testid=auto-archive-days]").exists()).toBe(false);
        expect(w.text()).toContain("Archives automatically after 30 days without activity (set by the owner).");
        await w.get("[role=switch]").trigger("click");
        expect(patches).toEqual([]);
    });
});
