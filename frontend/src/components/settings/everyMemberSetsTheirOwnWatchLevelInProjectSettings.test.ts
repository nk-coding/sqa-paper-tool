// Guard (ADR 6 §3): project settings → Notifications shows the member's own watch level (participating
// by default) as four choices with hints; choosing one saves it for this member only. The line below
// names where notifications go: the app and each confirmed, switched-on channel with its cadence.
import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { computed, ref } from "vue";
import { createI18n } from "vue-i18n";
import { createMemoryHistory, createRouter } from "vue-router";
import { messages } from "@/i18n";
import { PROJECT_SHELL } from "@/components/layout/projectShell";

const calls: { path: string; method?: string; body?: unknown }[] = [];
vi.mock("@/lib/api", async (orig) => ({
    ...(await orig<typeof import("@/lib/api")>()),
    request: vi.fn(async (path: string, opts: { method?: string; body?: { level?: string } } = {}) => {
        calls.push({ path, method: opts.method, body: opts.body });
        if (path === "/me/notify-channels") return { channels: [
            { channel: "mail", available: true, verified: true, paused: false, cadence: "hourly", address: "ada@example.org" },
            { channel: "rocketchat", available: false, verified: false, paused: false, cadence: "soon", address: "" },
        ] };
        return { level: opts.body?.level ?? "participating" };
    }),
}));

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    calls.length = 0;
});

describe("the watch level in the project settings", () => {
    it("starts at participating and saves the member's choice", async () => {
        const shell = { projectId: computed(() => "p1"), role: computed(() => "viewer"), guest: false, project: ref(null) };
        const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
        const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/", component: { render: () => null } }] });
        await router.push("/?projectSettings=notifications");
        const Settings = (await import("./ProjectNotifySettings.vue")).default;
        wrapper = mount(Settings, { global: { plugins: [i18n, router], provide: { [PROJECT_SHELL as symbol]: shell } }, attachTo: document.body });
        await flushPromises();
        const levels = wrapper.findAll("[data-level]");
        expect(levels.map((l) => l.attributes("data-level"))).toEqual(["all", "participating", "mentions", "off"]);
        expect(wrapper.get("[data-level=participating] [role=radio]").attributes("aria-checked")).toBe("true");
        expect(wrapper.text()).toContain("@mentions only");
        expect(wrapper.get("[data-testid=notify-where]").text()).toContain("in the app (the bell in the rail); by mail to ada@example.org (Hourly)");
        expect(wrapper.get("[data-testid=notify-where] a").attributes("href")).toBe("/?settings=notifications");
        await wrapper.get("[data-level=mentions] [role=radio]").trigger("click");
        await flushPromises();
        expect(calls.at(-1)).toEqual({ path: "/projects/p1/notify-level", method: "PUT", body: { level: "mentions" } });
        expect(wrapper.get("[data-level=mentions] [role=radio]").attributes("aria-checked")).toBe("true");
    });
});
