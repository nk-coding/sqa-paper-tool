import { afterEach, describe, expect, it } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { defineComponent, h, nextTick, ref } from "vue";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import Sheet from "./Sheet.vue";
import { closesOnRelease } from "./sheetDrag";

/**
 * The bottom sheet of the mobile shell (ADR 7 §2) is a dialog: opening it moves the focus onto the
 * sheet itself (not into its first text field, which would bring up a phone's keyboard), Tab stays
 * inside it, Escape closes it and the focus goes back to the control that opened it. Dragging its
 * handle closes it when pulled far enough or flicked, and springs back otherwise.
 */
let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    document.body.innerHTML = "";
});

const Host = defineComponent({
    setup() {
        const open = ref(false);
        return () => [
            h("button", { id: "opener", onClick: () => (open.value = true) }, "open"),
            h(Sheet, { open: open.value, "onUpdate:open": (v: boolean) => (open.value = v), title: "Thread" }, {
                default: () => [h("textarea", { id: "reply" }), h("button", { id: "send" }, "send")],
            }),
        ];
    },
});

async function opened(): Promise<HTMLButtonElement> {
    const i18n = createI18n({ legacy: false, locale: "en", messages });
    wrapper = mount(Host, { attachTo: document.body, global: { plugins: [i18n] } });
    const opener = document.getElementById("opener") as HTMLButtonElement;
    opener.focus();
    opener.click();
    await flushPromises();
    await nextTick();
    return opener;
}

const sheet = () => document.querySelector<HTMLElement>("[data-sheet]");
const key = (el: Element, k: string, shiftKey = false) =>
    el.dispatchEvent(new KeyboardEvent("keydown", { key: k, shiftKey, bubbles: true, cancelable: true }));

describe("a sheet takes the focus, keeps it inside and gives it back", () => {
    it("focuses the sheet itself on opening, not its text field", async () => {
        await opened();
        expect(sheet()).not.toBeNull();
        expect(document.activeElement).toBe(sheet());
        expect(sheet()!.getAttribute("role")).toBe("dialog");
        expect(sheet()!.querySelector("[data-sheet-title]")!.textContent).toBe("Thread");
    });

    it("wraps Tab from its last control to its first and Shift+Tab back", async () => {
        await opened();
        const send = document.getElementById("send")!;
        const close = sheet()!.querySelector<HTMLElement>("[data-sheet-close]")!;
        send.focus();
        key(send, "Tab");
        expect(document.activeElement).toBe(close);
        key(close, "Tab", true);
        expect(document.activeElement).toBe(send);
    });

    it("closes on Escape and gives the focus back to its opener", async () => {
        const opener = await opened();
        key(sheet()!, "Escape");
        await flushPromises();
        await new Promise((r) => setTimeout(r, 0));
        expect(document.querySelector("[data-sheet][data-state='open']")).toBeNull();
        expect(document.activeElement).toBe(opener);
    });

    it("closes when dragged a quarter of its height or flicked, and stays when barely pulled", () => {
        const t0 = { y: 0, t: 0 };
        expect(closesOnRelease(130, 500, t0, { y: 130, t: 1000 })).toBe(true); // a quarter of 500
        expect(closesOnRelease(160, 900, t0, { y: 160, t: 1000 })).toBe(true); // capped at 160 px
        expect(closesOnRelease(40, 500, { y: 20, t: 100 }, { y: 40, t: 110 })).toBe(true); // 2 px/ms flick
        expect(closesOnRelease(40, 500, { y: 38, t: 100 }, { y: 40, t: 200 })).toBe(false);
    });
});
