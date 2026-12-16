// Guard: the margin's comment boxes (and the chat composer) grow with what is typed, border
// included, up to a cap past which they scroll; emptied after sending, they shrink back.
import { describe, expect, it } from "vitest";
import { defineComponent, h, nextTick, ref, withDirectives } from "vue";
import { mount } from "@vue/test-utils";
import { fitToContent, vAutoGrow } from "./autoGrow";

/** jsdom lays nothing out: the content height follows the number of lines (20 px each), 2 px border. */
function fake(el: HTMLTextAreaElement) {
    Object.defineProperty(el, "scrollHeight", { get: () => el.value.split("\n").length * 20 });
    Object.defineProperty(el, "offsetHeight", { get: () => parseFloat(el.style.height || "0") || 22 });
    Object.defineProperty(el, "clientHeight", { get: () => (parseFloat(el.style.height || "0") || 22) - 2 });
    return el;
}

describe("auto-grow", () => {
    it("fits the content plus the border, then caps and scrolls", () => {
        const el = fake(document.createElement("textarea"));
        el.value = "a\nb\nc";
        fitToContent(el, 200);
        expect(el.style.height).toBe("62px");
        expect(el.style.overflowY).toBe("hidden");
        el.value = Array(20).fill("x").join("\n");
        fitToContent(el, 200);
        expect(el.style.height).toBe("200px");
        expect(el.style.overflowY).toBe("auto");
    });

    it("grows on input and shrinks back when the owner empties the field", async () => {
        const text = ref("");
        const w = mount(defineComponent(() => () => withDirectives(h("textarea", {
            value: text.value,
            onInput: (e: Event) => (text.value = (e.target as HTMLTextAreaElement).value),
        }), [[vAutoGrow]])));
        const el = fake(w.find("textarea").element as HTMLTextAreaElement);
        el.value = "one\ntwo\nthree\nfour";
        el.dispatchEvent(new Event("input"));
        expect(el.style.height).toBe("82px");
        text.value = "";
        await nextTick();
        expect(el.style.height).toBe("22px");
    });
});
