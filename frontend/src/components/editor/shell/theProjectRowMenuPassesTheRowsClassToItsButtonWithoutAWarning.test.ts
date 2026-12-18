// Guard: ProjectRowMenu renders a fragment (menu + delete dialog), so the `class` its row gives it
// (`my-auto`) is bound to the "…" button explicitly; Vue would otherwise drop it and warn
// "Extraneous non-props attributes" on the projects page.
import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { TooltipProvider } from "reka-ui";
import { defineComponent, h } from "vue";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import type { ProjectSummary } from "@/lib/writing/types";

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    vi.restoreAllMocks();
});

describe("ProjectRowMenu", () => {
    it("puts the row's class on its menu button and warns about nothing", async () => {
        const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
        const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
        const Menu = (await import("./ProjectRowMenu.vue")).default;
        const project = { id: "p1", title: "Survey", role: "owner", archived: false, tags: [] } as unknown as ProjectSummary;
        const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(Menu, { class: "my-auto", project, tags: [] })));
        wrapper = mount(Host, { global: { plugins: [i18n] }, attachTo: document.body });
        await flushPromises();
        expect(document.querySelector("[data-testid=project-row-menu]")?.classList.contains("my-auto")).toBe(true);
        expect(warn.mock.calls.flat().join(" ")).not.toMatch(/Extraneous non-props attributes/);
    });
});
