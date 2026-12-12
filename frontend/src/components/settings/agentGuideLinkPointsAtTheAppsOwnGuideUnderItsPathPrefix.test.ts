import { afterEach, describe, expect, it, vi } from "vitest";
import { mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import { AGENT_CLIENTS, agentGuideUrl } from "@/lib/agentClients";

/**
 * Agents usually have no docs site: the app serves its own guide (`GET <app>/api/v1/agent/guide`,
 * docs/develop/agent-api.md). The token settings link it with the app's path prefix (the `<base>`
 * element, lib/basePath.ts), whether or not VITE_DOCS_URL names a docs site.
 */
let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    document.head.querySelector("base")?.remove();
    vi.resetModules();
});

const COMPONENTS = {
    AgentGuideLink: () => import("./AgentGuideLink.vue"),
    AgentConnect: () => import("./AgentConnect.vue"),
};

async function mountUnder(prefix: string, file: keyof typeof COMPONENTS) {
    const base = document.createElement("base");
    base.href = `${window.location.origin}${prefix}/`;
    document.head.append(base);
    vi.resetModules(); // BASE_PATH is read from the base element when lib/basePath loads
    const component = (await COMPONENTS[file]()).default;
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    wrapper = mount(component, { global: { plugins: [i18n], stubs: { TooltipButton: true } }, attachTo: document.body });
    return wrapper;
}

describe("the agent guide link", () => {
    it("is the REST guide below the app root, prefix included", () => {
        expect(agentGuideUrl("https://h.example/paper/")).toBe("https://h.example/paper/api/v1/agent/guide");
        expect(agentGuideUrl("https://h.example")).toBe("https://h.example/api/v1/agent/guide");
    });

    it("keeps the path prefix the app is served under", async () => {
        const link = (await mountUnder("/apps/paper", "AgentGuideLink")).get("[data-testid=agent-guide-link]");
        const expected = `${window.location.origin}/apps/paper/api/v1/agent/guide`;
        expect(link.attributes("href")).toBe(expected);
        expect(link.text()).toBe(expected);
    });

    it("shows in Connect an agent without a docs site, and the generic snippet fetches it", async () => {
        const connect = await mountUnder("/paper", "AgentConnect");
        const expected = `${window.location.origin}/paper/api/v1/agent/guide`;
        expect(connect.get("[data-testid=agent-guide-link]").attributes("href")).toBe(expected);
        expect(AGENT_CLIENTS.find((c) => c.id === "other")!.config("https://h.example/paper")).toContain(
            "https://h.example/paper/api/v1/agent/guide",
        );
    });
});
