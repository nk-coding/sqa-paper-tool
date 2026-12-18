import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mount, type VueWrapper } from "@vue/test-utils";
import { defineComponent, h, nextTick, type Ref } from "vue";
import { KEYBOARD_SETTLE_MS, useKeyboardOpen } from "./keyboard";

/**
 * ADR 7 §1: the tab bar steps aside only while the on-screen keyboard is up. A tap into a text field
 * brings it up; a field focused by code (the chat focusing its composer when it opens) does not, so the
 * bar stays. Where the visual viewport tells, it decides: shrunk by a keyboard's height means up, back to
 * full height (Android's back key) means down although the field keeps the focus. Checkboxes take no
 * text and never count.
 */
let wrapper: VueWrapper | null = null;
let open: Ref<boolean>;

class FakeViewport extends EventTarget {
    height = 844;
    scale = 1;
    set(height: number) {
        this.height = height;
        this.dispatchEvent(new Event("resize"));
    }
}

function start() {
    wrapper = mount(defineComponent({
        setup() {
            open = useKeyboardOpen();
            return () => h("div", [h("textarea", { id: "field" }), h("input", { id: "check", type: "checkbox" }), h("button", { id: "send" })]);
        },
    }), { attachTo: document.body });
}
const el = (id: string) => document.getElementById(id) as HTMLElement;
function tap(id: string) {
    el(id).dispatchEvent(new Event("pointerdown", { bubbles: true }));
    el(id).focus();
}

beforeEach(() => {
    vi.useFakeTimers();
    Object.defineProperty(window, "innerHeight", { configurable: true, value: 844 });
});
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    vi.useRealTimers();
    Object.defineProperty(window, "visualViewport", { configurable: true, value: undefined });
});

describe("the tab bar hides only while the keyboard is up", () => {
    it("counts a tap into a text field, not a field focused by code", async () => {
        start();
        el("field").focus();
        await nextTick();
        expect(open.value).toBe(false);
        el("field").blur();
        vi.advanceTimersByTime(KEYBOARD_SETTLE_MS);
        tap("field");
        await nextTick();
        expect(open.value).toBe(true);
    });

    it("never counts a checkbox, and comes back a moment after the field lost the focus", async () => {
        start();
        tap("check");
        await nextTick();
        expect(open.value).toBe(false);
        tap("field");
        tap("send");
        await nextTick();
        expect(open.value).toBe(true);
        vi.advanceTimersByTime(KEYBOARD_SETTLE_MS);
        expect(open.value).toBe(false);
    });

    it("follows the visual viewport where it tells: up for a field focused by code, down after the back key", async () => {
        const vv = new FakeViewport();
        Object.defineProperty(window, "visualViewport", { configurable: true, value: vv });
        start();
        el("field").focus();
        expect(open.value).toBe(false);
        vv.set(500);
        expect(open.value).toBe(true);
        vv.set(844);
        expect(open.value).toBe(false);
        vv.set(800); // the browser's bars, no keyboard
        expect(open.value).toBe(false);
    });
});
