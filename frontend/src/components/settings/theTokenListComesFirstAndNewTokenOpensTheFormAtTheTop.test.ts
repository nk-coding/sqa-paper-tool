import { afterEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { TooltipProvider } from "reka-ui";
import { createI18n } from "vue-i18n";
import { createPinia, setActivePinia } from "pinia";
import { messages } from "@/i18n";

/**
 * Agent tokens in the project settings: the existing tokens are what the panel shows first; the form
 * for a new one stays closed behind "New token" in the header, and the new secret appears at the top,
 * above the list, never below it. "Copy setup for agent" copies a text without the secret.
 */
const SECRET = "sqa_pat_abcdefABCDEF_thesecretthesecretthesecret";
const existing = { id: "t-1", name: "Old agent", prefix: "zzzzzzzzzzzz", scopes: ["read"], created_at: "2026-12-01T00:00:00Z",
    last_used_at: null, revoked_at: null, expires_at: null };
const made = { ...existing, id: "t-2", name: "New agent", prefix: "abcdefABCDEF" };
const state = vi.hoisted(() => ({ tokens: [] as unknown[], copied: [] as string[] }));
vi.mock("@/lib/writing/api", () => ({
    projectApi: () => ({
        tokens: async () => state.tokens,
        git: async () => ({ clone_url: "https://papers.example.org/git/p.git" }),
        createToken: async () => {
            state.tokens = [made, existing];
            return { token: made, secret: SECRET };
        },
    }),
}));
vi.mock("@/stores/auth", () => ({
    useAuthStore: () => ({ me: { username: "ada" }, load: async () => undefined }),
}));
vi.mock("@/lib/paper", async (orig) => ({
    ...(await orig<typeof import("@/lib/paper")>()),
    copyText: async (text: string) => {
        state.copied.push(text);
        return true;
    },
}));

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
});

async function open() {
    setActivePinia(createPinia());
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const TokensPanel = (await import("./TokensPanel.vue")).default;
    const props = { project: { id: "pr-1", title: "Survey", slug: "survey" }, canCreate: true };
    const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(TokensPanel, props)));
    wrapper = mount(Host, {
        global: { plugins: [i18n], stubs: { AgentConnect: true, AgentGuideLink: true } },
        attachTo: document.body,
    });
    await flushPromises();
    return wrapper;
}

describe("agent tokens in the project settings", () => {
    it("shows the existing tokens and keeps the form closed until New token is pressed", async () => {
        state.tokens = [existing];
        const w = await open();
        expect(w.text()).toContain("Old agent");
        expect(w.find("[data-testid=new-token-form]").exists()).toBe(false);
        await w.get("[data-testid=new-token]").trigger("click");
        const form = w.get("[data-testid=new-token-form]");
        const html = w.html();
        expect(html.indexOf("new-token-form")).toBeLessThan(html.indexOf("Old agent"));
        expect(form.element.contains(document.activeElement)).toBe(true);
    });

    it("shows the new secret above the list and copies a setup text without it", async () => {
        state.tokens = [existing];
        state.copied = [];
        const w = await open();
        await w.get("[data-testid=new-token]").trigger("click");
        await w.get("#tok-name").setValue("New agent");
        await w.get("[data-testid=new-token-form]").trigger("submit");
        await flushPromises();
        expect(w.find("[data-testid=new-token-form]").exists()).toBe(false);
        const html = w.html();
        expect(html.indexOf("token-secret")).toBeLessThan(html.indexOf("Old agent"));
        expect(w.get("[data-testid=token-secret]").text()).toContain(SECRET);
        await w.get("[data-testid=token-secret] [data-testid=copy-agent-setup]").trigger("click");
        await flushPromises();
        expect(state.copied).toHaveLength(1);
        expect(state.copied[0]).not.toContain(SECRET);
        expect(state.copied[0]).toContain("sqa_pat_abcdefABCDEF_<SECRET>");
    });
});
