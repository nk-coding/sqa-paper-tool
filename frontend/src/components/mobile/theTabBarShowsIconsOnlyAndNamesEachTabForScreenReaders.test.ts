import { afterEach, describe, expect, it } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { TooltipProvider } from "reka-ui";
import { defineComponent, h } from "vue";
import { createI18n } from "vue-i18n";
import { createMemoryHistory, createRouter } from "vue-router";
import { messages } from "@/i18n";
import MobileTabBar from "./MobileTabBar.vue";
import { mobileRedirect, screenOf, screenRoute, tabOf, visibleTabs, type MobileTab } from "./tabs";

/**
 * ADR 7 §1 (decided by the owner): below 768 px a project has a bottom tab bar PDF · Review · Literature
 * · Chat · More, icons only like the rail — every tab names itself to screen readers (aria-label), no
 * tab carries text (the unread badge on Review is a pill hidden from screen readers, its count is in
 * the name), the active tab is marked by its background and `aria-current`. Each route marks its tab;
 * a project opens on the PDF tab; links made for the desktop land on the same thing on a phone.
 */
let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
});

async function bar(active: MobileTab, reviewUnread = 0) {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/:rest(.*)*", component: { render: () => null } }] });
    await router.push("/p/p1");
    const i18n = createI18n({ legacy: false, locale: "en", messages });
    const tabs = visibleTabs({ guest: false, manuscript: true });
    wrapper = mount(
        defineComponent({
            setup: () => () => h(TooltipProvider, null, () =>
                h(MobileTabBar, { tabs, active, reviewUnread, moreOpen: false, routeFor: (t: MobileTab) => `/p/p1/${t}` })),
        }),
        { global: { plugins: [router, i18n] } },
    );
    await flushPromises();
    return wrapper.findAll("[data-mobile-tab]");
}

describe("the tab bar shows icons only and names each tab for screen readers", () => {
    it("has PDF, Review, Literature, Chat and More, each an icon with a name and no text", async () => {
        const tabs = await bar("pdf");
        expect(tabs.map((t) => t.attributes("aria-label"))).toEqual(["PDF", "Review", "Literature", "Chat", "More"]);
        for (const tab of tabs) {
            expect(tab.find("svg").exists()).toBe(true);
            expect(tab.text().trim()).toBe("");
        }
    });

    it("marks the active tab and puts the unread count of Review into its name, not into text", async () => {
        const tabs = await bar("review", 3);
        const review = tabs[1];
        expect(review.attributes("aria-current")).toBe("page");
        expect(review.attributes("aria-label")).toBe("Review · 3 unread");
        const badge = review.find("[data-tab-badge]");
        expect(badge.attributes("aria-hidden")).toBe("true");
        const text = review.element.cloneNode(true) as HTMLElement;
        text.querySelector("[data-tab-badge]")?.remove();
        expect(text.textContent?.trim()).toBe("");
        expect(tabs[0].attributes("aria-current")).toBeUndefined();
    });

    it("leaves out what a viewer does not have: Chat for guests, PDF and Review without a manuscript", () => {
        expect(visibleTabs({ guest: true, manuscript: true }).map((t) => t.id)).toEqual(["pdf", "review", "literature", "more"]);
        expect(visibleTabs({ guest: false, manuscript: false }).map((t) => t.id)).toEqual(["literature", "chat", "more"]);
    });
});

describe("each project route marks its tab on a phone", () => {
    const member = { guest: false, manuscript: true };
    it("opens a project on the PDF tab and marks the tab of every screen", () => {
        expect(tabOf(screenOf("project"))).toBe("pdf");
        expect(tabOf(screenOf("project-review"))).toBe("review");
        expect(tabOf(screenOf("shared-paper"))).toBe("literature");
        expect(tabOf(screenOf("project-report"))).toBe("chat");
        expect(["project-verify", "project-files", "project-history", "project-share", "project-sources"].map((n) => tabOf(screenOf(n)))).toEqual(
            ["more", "more", "more", "more", "more"],
        );
    });

    it("lands desktop links on the same thing shown the mobile way", () => {
        // A notification's thread on the manuscript: the PDF tab, which opens the thread's sheet.
        expect(mobileRedirect("files", { thread: "t1" }, member)).toBe("home");
        expect(mobileRedirect("files", {}, member)).toBeNull();
        expect(mobileRedirect("search", {}, member)).toBe("home");
        expect(mobileRedirect("home", {}, { guest: false, manuscript: false })).toBe("related");
        expect(mobileRedirect("chat", {}, { guest: true, manuscript: true })).toBe("home");
        expect(mobileRedirect("verify", {}, { guest: true, manuscript: true })).toBeNull();
        expect(mobileRedirect("chat", {}, member)).toBeNull();
    });

    it("links screens for members by project and for guests by their share link", () => {
        expect(screenRoute("home", { projectId: "p1" })).toEqual({ name: "project", params: { projectId: "p1" }, query: {} });
        expect(screenRoute("review", { token: "tk" }, { a: "1" })).toEqual({ name: "shared-review", params: { token: "tk" }, query: { a: "1" } });
    });
});
