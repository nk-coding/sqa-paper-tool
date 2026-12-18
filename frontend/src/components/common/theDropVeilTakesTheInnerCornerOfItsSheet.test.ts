import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { h, nextTick } from "vue";
import FileDrop from "./FileDrop.vue";

/**
 * Every drop target fills a `.sheet` (rounded-lg, a 1 px edge, clipped). The dashed veil shown while a
 * file is dragged over takes the sheet's inner corner: inheriting the radius would find the square
 * wrapper, and the sheet's clip would cut the dashed corners off.
 */
function dragEnter(el: Element) {
    const e = new Event("dragenter", { bubbles: true, cancelable: true });
    Object.defineProperty(e, "dataTransfer", { value: { types: ["Files"], files: [] } });
    el.dispatchEvent(e);
}

describe("the drop veil takes the inner corner of its sheet", () => {
    it("is rounded like the inside of a sheet, not inherited from its square wrapper", async () => {
        const wrapper = mount(FileDrop, { props: { label: "Drop" }, slots: { default: () => h("p", "content") } });
        dragEnter(wrapper.element);
        await nextTick();
        const veil = wrapper.find(".border-dashed");
        expect(veil.exists()).toBe(true);
        expect(veil.classes()).toContain("rounded-[calc(var(--radius-lg)-1px)]");
        expect(veil.classes().some((c) => c.includes("inherit"))).toBe(false);
        wrapper.unmount();
    });
});
