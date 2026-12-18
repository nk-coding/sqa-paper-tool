import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, nextTick, ref } from "vue";
import { createI18n } from "vue-i18n";
import { mount, type VueWrapper } from "@vue/test-utils";
import { TooltipProvider } from "reka-ui";
import { messages } from "@/i18n";
import { BarItem, BarMore, naturalWidth, roomOf, useFittingBar } from ".";

// Guard (docs/develop/architecture.md "Bars that fit"): a fitting bar with a measured width keeps its
// content inside: compact forms first, then the least important items into "…", a title truncating
// down to its minimum; given room again, everything comes back. jsdom lays nothing out, so widths
// come from `data-w` of the items' content (compact forms render a smaller `data-w`).
const WIDTHS = new WeakMap<Element, number>();
let room = 600;

beforeEach(() => {
    vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => setTimeout(() => cb(0), 0));
    vi.stubGlobal("cancelAnimationFrame", (id: number) => clearTimeout(id));
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
        const own = this.querySelector<HTMLElement>("[data-w]");
        const w = WIDTHS.get(this) ?? (own ? Number(own.dataset.w) : 0);
        return { width: w, height: 28, x: 0, y: 0, top: 0, left: 0, right: w, bottom: 28, toJSON: () => ({}) } as DOMRect;
    });
    vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockImplementation(function (this: HTMLElement) {
        return Number(this.dataset.w ?? 0);
    });
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockImplementation(function (this: HTMLElement) {
        return this.dataset.fittingBar !== undefined ? room : 0;
    });
});
afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    wrapper?.unmount();
});

const item = (label: string, w: number, cw?: number) => ({ compact }: { compact: boolean }) => h("span", { "data-w": compact && cw ? cw : w }, label);
const Bar = defineComponent(() => {
    const el = ref<HTMLElement | null>(null);
    useFittingBar(el);
    return () => h("div", { ref: el, "data-fitting-bar": "", style: "display:flex" }, [
        h(BarItem, { priority: 90, flex: 120 }, () => h("span", { "data-w": 300 }, "A long project title")),
        h(BarItem, { priority: 85, compact: true }, { default: item("Compile", 100, 32) }),
        h(BarItem, { priority: 40 }, { default: item("Download", 32), menu: () => h("div", { "data-menu": "download" }, "Download") }),
        h(BarItem, { priority: 20, hideable: true }, { default: item("Presence", 80) }),
        h(BarMore),
    ]);
});

let wrapper: VueWrapper | undefined;
async function settle() {
    for (let i = 0; i < 12; i++) {
        await new Promise((r) => setTimeout(r, 1));
        await nextTick();
    }
}
async function mountAt(width: number) {
    room = width;
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    wrapper = mount(defineComponent(() => () => h(TooltipProvider, null, () => h(Bar))), { global: { plugins: [i18n] }, attachTo: document.body });
    await settle();
    return wrapper;
}
const shown = (w: VueWrapper) => w.findAll("[data-w]").map((e) => e.text());
const bar = (w: VueWrapper) => w.find("[data-fitting-bar]").element as HTMLElement;

describe("a fitting bar", () => {
    it("shows everything in full when there is room", async () => {
        const w = await mountAt(600);
        expect(shown(w)).toEqual(["A long project title", "Compile", "Download", "Presence"]);
        expect(w.find("[data-bar-more]").exists()).toBe(false);
    });

    it("folds the least important items first and keeps the content inside the bar", async () => {
        const w = await mountAt(300);
        // title 120 (its minimum) + compile 100 + download 32 = 252 fits without presence
        expect(shown(w)).toEqual(["A long project title", "Compile", "Download"]);
        expect(naturalWidth(bar(w))).toBeLessThanOrEqual(roomOf(bar(w)));
    });

    it("moves an item with a menu form into the … menu, then compacts what must stay", async () => {
        const w = await mountAt(190);
        expect(shown(w)).toEqual(["A long project title", "Compile"]);
        expect(w.find("[data-bar-more]").exists()).toBe(true);
        expect(w.find("[data-w='32']").exists()).toBe(true);
    });

    it("gives the room back when the bar grows", async () => {
        const w = await mountAt(190);
        room = 600;
        window.dispatchEvent(new Event("resize"));
        await settle();
        expect(shown(w)).toEqual(["A long project title", "Compile", "Download", "Presence"]);
    });
});
