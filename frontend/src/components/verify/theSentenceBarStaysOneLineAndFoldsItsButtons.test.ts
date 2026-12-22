import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, nextTick, ref } from "vue";
import { mount, type VueWrapper } from "@vue/test-utils";
import { TooltipProvider } from "reka-ui";
import { i18n } from "@/i18n";
import SentenceBar from "./SentenceBar.vue";

// Guard (docs/develop/architecture.md "Bars that fit"): the head of Verify's middle column stays one line
// in a narrow column: its buttons go into "…", the Source/PDF switch shows icons, "1 of 294" shortens.
// jsdom lays nothing out: an item is as wide as its visible text (7 px a letter) and its icons (24 px each).
let room = 600;
let wrapper: VueWrapper | undefined;

beforeEach(() => {
    i18n.global.locale.value = "en";
    vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => setTimeout(() => cb(0), 0));
    vi.stubGlobal("cancelAnimationFrame", (id: number) => clearTimeout(id));
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
        const copy = this.cloneNode(true) as HTMLElement;
        copy.querySelectorAll(".sr-only").forEach((e) => e.remove());
        const width = (copy.textContent ?? "").trim().length * 7 + copy.querySelectorAll("svg").length * 24;
        return { width, height: 28, x: 0, y: 0, top: 0, left: 0, right: width, bottom: 28, toJSON: () => ({}) } as DOMRect;
    });
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockImplementation(function (this: HTMLElement) {
        return this.dataset.fittingBar !== undefined ? room : 0;
    });
});
afterEach(() => {
    wrapper?.unmount();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
});

async function at(width: number, canRemove = true) {
    room = width;
    const view = ref<"source" | "pdf">("pdf");
    const Host = defineComponent(() => () => h(TooltipProvider, null, () => h(SentenceBar, {
        view: view.value, "onUpdate:view": (v: "source" | "pdf") => (view.value = v),
        position: 1, total: 294, canCheck: true, checking: false, canRemove, busy: false,
    })));
    wrapper = mount(Host, { global: { plugins: [i18n] }, attachTo: document.body });
    for (let i = 0; i < 16; i++) {
        await new Promise((r) => setTimeout(r, 1));
        await nextTick();
    }
    return wrapper;
}
const states = (w: VueWrapper) => ({
    position: w.find("[data-verify-position]").text(),
    switch: w.find("[data-verify-view-switch]").exists() ? (w.find("[data-verify-view-switch] svg").exists() ? "icons" : "words") : "menu",
    editor: w.find("[aria-label^='Open in editor']").exists(),
    check: w.find("[data-verify-check]").exists(),
});

describe("the head of Verify's middle column", () => {
    it("never wraps and shows everything when there is room", async () => {
        const w = await at(600);
        expect(w.find("[data-verify-bar]").classes()).toContain("whitespace-nowrap");
        expect(states(w)).toEqual({ position: "1 of 294", switch: "words", editor: true, check: true });
        expect(w.findAll("[data-bar-more]")).toHaveLength(1);
    });

    it("folds step by step, with one … for what left and what always lives there", async () => {
        expect(states(await at(230))).toMatchObject({ position: "1 of 294", switch: "words", check: false });
        wrapper!.unmount();
        expect(states(await at(180))).toEqual({ position: "1 of 294", switch: "icons", editor: false, check: false });
        wrapper!.unmount();
        const w = await at(125);
        expect(states(w)).toEqual({ position: "1/294", switch: "menu", editor: false, check: false });
        expect(w.findAll("[data-bar-more]")).toHaveLength(1);
        expect(w.find("[aria-label^='Previous']").exists() && w.find("[aria-label^='Next']").exists()).toBe(true);
    });

    it("has no … for a reader who may not delete, until something folds", async () => {
        expect((await at(600, false)).find("[data-bar-more]").exists()).toBe(false);
        wrapper!.unmount();
        const w = await at(180, false);
        expect(w.find("[data-bar-more]").exists()).toBe(true);
        expect(w.find("[data-verify-more]").exists()).toBe(false);
    });
});
