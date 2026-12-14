import { describe, expect, it } from "vitest";
import { defineComponent, h, nextTick, ref } from "vue";
import { mount } from "@vue/test-utils";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

/**
 * reka's SelectValue shows the selected item's text as it was when the item first rendered: a count
 * in an item label ("All statuses (23)") stays at the value it had before the data arrived ("(0)",
 * Literature → Claims). A select whose item labels change renders the trigger's label itself
 * (`<SelectValue>{{ label }}</SelectValue>`).
 */
const sources = import.meta.glob<string>("/src/**/*.vue", { query: "?raw", import: "default", eager: true });

/** Item text with a value in it: a count `(…{{ n }})` or an i18n parameter `{ n: … }`. */
const CHANGING_ITEM = /<SelectItem\b[^>]*>[^<]*(\(\{\{|\{ *n:)[^<]*<\/SelectItem>/;
const BARE_VALUE = /<SelectValue\b[^>]*\/>/;

function selects(src: string): string[] {
    return [...src.matchAll(/<Select\b[^>]*>[\s\S]*?<\/Select>/g)].map((m) => m[0]);
}

function triggerLabel(withSlot: boolean) {
    const n = ref(0);
    const Probe = defineComponent(() => () => h(Select, { modelValue: "all" }, () => [
        h(SelectTrigger, () => h(SelectValue, null, withSlot ? () => `All (${n.value})` : undefined)),
        h(SelectContent, () => h(SelectItem, { value: "all" }, () => `All (${n.value})`)),
    ]));
    return { wrapper: mount(Probe, { attachTo: document.body }), n };
}

describe("select triggers render labels that change themselves", () => {
    it("renders the trigger's label in every select whose item labels hold a value", () => {
        const offenders = Object.entries(sources).flatMap(([file, src]) =>
            selects(src).filter((s) => CHANGING_ITEM.test(s) && BARE_VALUE.test(s)).map(() => file));
        expect(offenders).toEqual([]);
    });

    it("follows the value when the trigger renders its label", async () => {
        const { wrapper, n } = triggerLabel(true);
        await nextTick();
        n.value = 23;
        await nextTick();
        expect(wrapper.find("[data-slot=select-value]").text()).toBe("All (23)");
        wrapper.unmount();
    });
});
