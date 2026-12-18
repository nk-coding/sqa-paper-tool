import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createPinia } from "pinia";
import { defineComponent, h, nextTick } from "vue";
import { createI18n } from "vue-i18n";
import { createMemoryHistory, createRouter } from "vue-router";
import { messages } from "@/i18n";
import { PHONE_CLASS, PHONE_QUERY, resetViewport, useViewport } from "@/lib/viewport";

/**
 * ADR 7 §1: one media query, below 768 px, decides between the desktop shell and the mobile shell. A
 * project opens in the desktop workbench at 768 px and wider and in the mobile shell below — on the
 * same session, which survives a switch (a window resized, a tablet turned) — and the document root
 * carries `phone` while it is one (the `phone:` variant and the touch-target rule hang on it).
 */
vi.mock("@/components/editor/shell/ProjectWorkbench.vue", () => ({
    default: defineComponent({ name: "ProjectWorkbench", props: ["session"], setup: (p) => () => h("div", { "data-shell": "desktop", "data-session": p.session.id }) }),
}));
vi.mock("@/components/mobile/MobileWorkbench.vue", () => ({
    __esModule: true,
    default: defineComponent({ name: "MobileWorkbench", props: ["session"], setup: (p) => () => h("div", { "data-shell": "mobile", "data-session": p.session.id }) }),
}));
const sessions = vi.hoisted(() => ({ made: 0 }));
vi.mock("@/components/editor/shell/session", () => ({
    createEditorSession: (o: { projectId: string }) => ({
        id: `s${++sessions.made}`,
        ctx: { projectId: o.projectId },
        missing: { value: false },
        start: async () => undefined,
        dispose: () => undefined,
    }),
}));

/** A media query list for `matchMedia` whose answer the test sets. */
function fakeScreen(width: number) {
    const listeners = new Set<(e: { matches: boolean }) => void>();
    const answer = (w: number) => w <= 767.98;
    const mq = { matches: answer(width), media: PHONE_QUERY, addEventListener: (_: string, fn: (e: { matches: boolean }) => void) => listeners.add(fn), removeEventListener: () => undefined };
    const other = { matches: false, media: "", addEventListener: () => undefined, removeEventListener: () => undefined };
    vi.stubGlobal("matchMedia", (q: string) => (q === "(max-width: 767.98px)" ? mq : other));
    return {
        resize(w: number) {
            mq.matches = answer(w);
            listeners.forEach((fn) => fn({ matches: mq.matches }));
        },
    };
}

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    resetViewport();
    vi.unstubAllGlobals();
});

async function openProject() {
    const View = (await import("@/views/ProjectShellView.vue")).default;
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/p/:projectId", component: View, props: true }] });
    await router.push("/p/p1");
    const i18n = createI18n({ legacy: false, locale: "en", messages });
    wrapper = mount(defineComponent({ setup: () => () => h(View, { projectId: "p1" }) }), { global: { plugins: [createPinia(), router, i18n] } });
    await flushPromises();
    await new Promise((r) => setTimeout(r, 0));
    await flushPromises();
    return () => wrapper!.find("[data-shell]");
}

describe("a project opens in the mobile shell below 768 px", () => {
    it("is a phone up to 767.98 px and marks the document root while it is one", () => {
        const screen = fakeScreen(390);
        const { phone } = useViewport();
        expect(phone.value).toBe(true);
        expect(document.documentElement.classList.contains(PHONE_CLASS)).toBe(true);
        screen.resize(768);
        expect(phone.value).toBe(false);
        expect(document.documentElement.classList.contains(PHONE_CLASS)).toBe(false);
        // One query for the whole app: every caller shares the answer.
        expect(useViewport().phone.value).toBe(false);
    });

    it("shows the mobile shell on a phone and the desktop workbench from 768 px on", async () => {
        fakeScreen(767);
        const shell = await openProject();
        expect(shell().attributes("data-shell")).toBe("mobile");
        wrapper!.unmount();
        wrapper = null;
        resetViewport();
        fakeScreen(768);
        const desktop = await openProject();
        expect(desktop().attributes("data-shell")).toBe("desktop");
    });

    it("keeps the project's session when the window crosses the breakpoint", async () => {
        const screen = fakeScreen(1200);
        const shell = await openProject();
        const session = shell().attributes("data-session");
        screen.resize(390);
        await nextTick();
        await flushPromises();
        await new Promise((r) => setTimeout(r, 0));
        expect(shell().attributes("data-shell")).toBe("mobile");
        expect(shell().attributes("data-session")).toBe(session);
    });
});
