import { afterEach, describe, expect, it } from "vitest";
import { defineComponent, h, nextTick } from "vue";
import { createI18n } from "vue-i18n";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { TooltipProvider } from "reka-ui";
import { messages } from "@/i18n";
import Findable from "./Findable.vue";

// Guard (docs/develop/architecture.md "Find in page"): Ctrl/Cmd+F inside a find scope opens its find bar, counts the
// matches across inline elements and steps through them; Ctrl+F elsewhere is not taken; Esc closes.
const Host = defineComponent(() => () => h(TooltipProvider, null, () => h("div", [
    h("button", { id: "outside" }, "outside chaos"),
    h(Findable, null, () => h("article", { id: "inside" }, [h("p", ["We apply ", h("b", "chaos"), " engineering."]), h("p", "Chaos again; CHAOS.")])),
])));

let wrapper: VueWrapper | undefined;
afterEach(() => wrapper?.unmount());

const ctrlF = (target: EventTarget) => {
    const e = new KeyboardEvent("keydown", { key: "f", ctrlKey: true, bubbles: true, cancelable: true });
    target.dispatchEvent(e);
    return e;
};

async function setup() {
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    wrapper = mount(Host, { global: { plugins: [i18n] }, attachTo: document.body });
    await nextTick();
    return wrapper;
}

async function type(w: VueWrapper, text: string) {
    await w.find("[data-find-bar] input").setValue(text);
    await w.find("[data-find-bar] input").trigger("keydown", { key: "Enter" });
    await flushPromises();
}

describe("find in page", () => {
    it("leaves Ctrl+F alone while the keyboard is elsewhere", async () => {
        const w = await setup();
        (document.getElementById("outside") as HTMLElement).focus();
        expect(ctrlF(document.activeElement!).defaultPrevented).toBe(false);
        await nextTick();
        expect(w.find("[data-find-bar]").exists()).toBe(false);
    });

    it("opens inside the viewer, counts matches across inline elements and steps through them", async () => {
        const w = await setup();
        const scope = w.find("[data-findable]").element as HTMLElement;
        scope.focus();
        expect(ctrlF(scope).defaultPrevented).toBe(true);
        await nextTick();
        expect(w.find("[data-find-bar]").exists()).toBe(true);
        await type(w, "chaos eng");
        expect(w.find("[data-find-count]").text()).toBe("1 / 1");
        await type(w, "chaos");
        expect(w.find("[data-find-count]").text()).toBe("1 / 3");
        await w.find("[data-find-bar] input").trigger("keydown", { key: "Enter", shiftKey: true });
        expect(w.find("[data-find-count]").text()).toBe("3 / 3");
        // Without the Highlight API (jsdom) the current match is the selection.
        expect(window.getSelection()?.toString()).toBe("CHAOS");
    });

    it("closes on Esc and gives the keyboard back to the viewer", async () => {
        const w = await setup();
        const scope = w.find("[data-findable]").element as HTMLElement;
        scope.focus();
        ctrlF(scope);
        await nextTick();
        await w.find("[data-find-bar] input").trigger("keydown", { key: "Escape" });
        expect(w.find("[data-find-bar]").exists()).toBe(false);
        expect(document.activeElement).toBe(scope);
    });
});
