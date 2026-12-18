// Guard (ADR 6 §4): the bell sits in the rail as an icon with its name (and the unread count) as the
// tooltip and a dot while anything is unread; the inbox lists who did what where, unread rows marked;
// a row opens its deep link and is marked read; "Mark all as read" clears the dot.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { flushPromises, mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { createMemoryHistory, createRouter } from "vue-router";
import { TooltipProvider } from "reka-ui";
import { defineComponent, h } from "vue";
import { messages } from "@/i18n";
import type { AppNotification } from "@/lib/notifications/types";

const calls: { path: string; body?: unknown }[] = [];
const inbox: AppNotification[] = [
    {
        id: "n1", kind: "comment.reply", reason: "mention", read_at: null, created_at: new Date().toISOString(),
        project: { id: "p1", title: "Thesis" }, actor: { label: "Ben", via: "token" }, target: { type: "thread", id: "t1" },
        file_id: "f1", file_path: "intro.tex", snippet: "@ada see Table 2", detail: {},
    },
    {
        id: "n2", kind: "claim.reviewed", reason: "participant", read_at: "2026-12-17T10:00:00Z", created_at: "2026-12-17T09:00:00Z",
        project: { id: "p1", title: "Thesis" }, actor: { label: "Carla", via: "user" }, target: { type: "claim", id: "c1" },
        file_id: "f1", file_path: "intro.tex", snippet: null, detail: { state: "rejected" },
    },
];
vi.mock("@/lib/api", async (orig) => ({
    ...(await orig<typeof import("@/lib/api")>()),
    request: vi.fn(async (path: string, opts: { body?: unknown } = {}) => {
        calls.push({ path, body: opts.body });
        if (path === "/me/notifications") return { items: inbox, unread: 1 };
        return { unread: 0 };
    }),
}));

beforeEach(() => {
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
    setActivePinia(createPinia());
    calls.length = 0;
});
afterEach(() => (document.body.innerHTML = ""));

async function bell() {
    const router = createRouter({ history: createMemoryHistory(), routes: [
        { path: "/", component: { render: () => null } },
        { path: "/p/:projectId/files", name: "project-files", component: { render: () => null } },
        { path: "/p/:projectId/verify", name: "project-verify", component: { render: () => null } },
        { path: "/p/:projectId", name: "project", component: { render: () => null } },
    ] });
    await router.push("/");
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const NotificationBell = (await import("./NotificationBell.vue")).default;
    const Host = defineComponent({ setup: () => () => h(TooltipProvider, () => h(NotificationBell)) });
    const w = mount(Host, { global: { plugins: [i18n, router] }, attachTo: document.body });
    await flushPromises();
    return { w, router };
}

describe("the notification bell", () => {
    it("is an icon with a tooltip label and an unread dot", async () => {
        const { w } = await bell();
        const button = w.get("[data-rail=notifications]");
        expect(button.attributes("aria-label")).toBe("Notifications · 1 unread");
        expect(button.text()).toBe("");
        expect(w.find("[data-testid=notifications-dot]").exists()).toBe(true);
    });

    it("lists who did what where and opens a row's target, marking it read", async () => {
        const { w, router } = await bell();
        await w.get("[data-rail=notifications]").trigger("click");
        await flushPromises();
        const rows = [...document.querySelectorAll<HTMLElement>("[data-notification]")];
        expect(rows.map((r) => r.dataset.notification)).toEqual(["n1", "n2"]);
        expect(rows[0].textContent).toContain("Ben (via agent) mentioned you");
        expect(rows[0].textContent).toContain("Thesis · intro.tex");
        expect(rows[0].hasAttribute("data-unread")).toBe(true);
        expect(rows[1].textContent).toContain("Carla marked a claim rejected");
        rows[0].click();
        await flushPromises();
        expect(router.currentRoute.value.fullPath).toBe("/p/p1/files?thread=t1");
        expect(calls).toContainEqual({ path: "/me/notifications/read", body: { ids: ["n1"] } });
        expect(w.find("[data-testid=notifications-dot]").exists()).toBe(false);
    });
});
