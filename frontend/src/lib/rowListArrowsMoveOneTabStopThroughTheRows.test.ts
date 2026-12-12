import { afterEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, nextTick, ref } from "vue";
import { mount, type VueWrapper } from "@vue/test-utils";
import { rowTarget, useRowListKeys } from "./rowList";

/** A list like the Literature sidebar: each row a box with its main link inside and an action. */
function listOf(names: string[], opts: { active?: string; onOpen?: (n: string) => void } = {}) {
    const items = ref(names);
    const List = defineComponent(() => {
        const list = ref<HTMLElement | null>(null);
        useRowListKeys(list);
        return () =>
            h("ul", { ref: list }, items.value.map((n) =>
                h("li", { key: n, class: "row-focus", "data-row": "" }, [
                    h("a", {
                        href: `#${n}`,
                        "data-row-main": "",
                        "data-name": n,
                        "aria-current": n === opts.active ? "page" : undefined,
                        onClick: (e: Event) => (e.preventDefault(), opts.onOpen?.(n)),
                    }, n),
                    h("button", { type: "button", "data-action": n }, "x"),
                    h("input", { "data-field": n }),
                ]),
            ));
    });
    const wrapper = mount(List, { attachTo: document.body });
    return { wrapper, items };
}

const main = (w: VueWrapper, n: string) => w.find(`[data-name="${n}"]`).element as HTMLElement;
const press = (el: Element, key: string) => {
    const e = new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
    el.dispatchEvent(e);
    return e;
};
const tabStops = (w: VueWrapper) =>
    w.findAll("a, button, input").filter((x) => (x.element as HTMLElement).tabIndex >= 0).map((x) => x.attributes("data-name") ?? x.attributes("data-action") ?? x.attributes("data-field"));

let mounted: VueWrapper | null = null;
afterEach(() => mounted?.unmount());

describe("a list of rows", () => {
    it("is one tab stop: the active row, with that row's own controls", async () => {
        const { wrapper } = listOf(["a", "b", "c"], { active: "b" });
        mounted = wrapper;
        await nextTick();
        expect(tabStops(wrapper)).toEqual(["b", "b", "b"]);
    });

    it("moves the focus row by row with the arrows and stops at the ends", async () => {
        const { wrapper } = listOf(["a", "b", "c"]);
        mounted = wrapper;
        await nextTick();
        main(wrapper, "a").focus();
        expect(press(main(wrapper, "a"), "ArrowDown").defaultPrevented).toBe(true);
        expect(document.activeElement).toBe(main(wrapper, "b"));
        press(main(wrapper, "b"), "ArrowDown");
        press(main(wrapper, "c"), "ArrowDown");
        expect(document.activeElement).toBe(main(wrapper, "c"));
        press(main(wrapper, "c"), "ArrowUp");
        expect(document.activeElement).toBe(main(wrapper, "b"));
        expect(tabStops(wrapper)).toEqual(["b", "b", "b"]);
    });

    it("jumps to the first and the last row with Home and End", async () => {
        const { wrapper } = listOf(["a", "b", "c", "d"]);
        mounted = wrapper;
        await nextTick();
        main(wrapper, "b").focus();
        press(main(wrapper, "b"), "End");
        expect(document.activeElement).toBe(main(wrapper, "d"));
        press(main(wrapper, "d"), "Home");
        expect(document.activeElement).toBe(main(wrapper, "a"));
    });

    it("opens the focused row with Enter and with Space", async () => {
        const onOpen = vi.fn();
        const { wrapper } = listOf(["a", "b"], { onOpen });
        mounted = wrapper;
        await nextTick();
        main(wrapper, "b").focus();
        expect(press(main(wrapper, "b"), "Enter").defaultPrevented).toBe(true);
        press(main(wrapper, "b"), " ");
        expect(onOpen.mock.calls).toEqual([["b"], ["b"]]);
    });

    it("leaves the keys of a field or an action in a row alone", async () => {
        const onOpen = vi.fn();
        const { wrapper } = listOf(["a", "b"], { onOpen });
        mounted = wrapper;
        await nextTick();
        const field = wrapper.find('[data-field="a"]').element as HTMLInputElement;
        field.focus();
        expect(press(field, "ArrowDown").defaultPrevented).toBe(false);
        expect(press(field, " ").defaultPrevented).toBe(false);
        expect(press(wrapper.find('[data-action="a"]').element, "Enter").defaultPrevented).toBe(false);
        expect(document.activeElement).toBe(field);
        expect(onOpen).not.toHaveBeenCalled();
    });

    it("keeps one tab stop when rows come and go", async () => {
        const { wrapper, items } = listOf(["a", "b"]);
        mounted = wrapper;
        await nextTick();
        main(wrapper, "b").focus();
        items.value = ["a", "c"];
        await nextTick();
        await Promise.resolve(); // the MutationObserver's turn
        expect(tabStops(wrapper)).toEqual(["a", "a", "a"]);
    });

    it("maps keys to the row they reach", () => {
        expect(rowTarget("ArrowDown", 4, 5)).toBe(4);
        expect(rowTarget("ArrowUp", 0, 5)).toBe(0);
        expect(rowTarget("End", 1, 5)).toBe(4);
        expect(rowTarget("Tab", 1, 5)).toBeNull();
    });
});
