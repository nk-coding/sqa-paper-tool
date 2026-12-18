import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mount, type VueWrapper } from "@vue/test-utils";
import { defineComponent, h, nextTick, type Ref } from "vue";
import { KEYBOARD_SETTLE_MS, useKeyboardOpen } from "./keyboard";

/**
 * ADR 7 §1: the tab bar steps aside only while the on-screen keyboard is up, and the keyboard shows only
 * as height taken off the screen: the visual viewport shrinks (Safari, Chrome on Android) or the window
 * does (browsers that resize the page). A tap into a text field without that (a desktop browser's phone
 * emulation, a hardware keyboard: the owner's "the bar still disappears" when tapping the chat's text box)
 * keeps the bar, and so does a field focused by code. Checkboxes take no text and never count.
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

function windowHeight(height: number) {
    Object.defineProperty(window, "innerHeight", { configurable: true, value: height });
    window.dispatchEvent(new Event("resize"));
}

function start(vv: FakeViewport | null) {
    Object.defineProperty(window, "visualViewport", { configurable: true, value: vv ?? undefined });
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
    it("keeps the bar for a tap into a text field that brings no keyboard", async () => {
        start(new FakeViewport());
        tap("field");
        await nextTick();
        vi.advanceTimersByTime(KEYBOARD_SETTLE_MS);
        expect(open.value).toBe(false);
    });

    it("hides it while the visual viewport is a keyboard's height lower, and brings it back when it is not", () => {
        const vv = new FakeViewport();
        start(vv);
        tap("field");
        vv.set(500);
        expect(open.value).toBe(true);
        vv.set(844); // Android's back key: the keyboard goes down, the field keeps the focus
        expect(open.value).toBe(false);
        vv.set(790); // the browser's bars, no keyboard
        expect(open.value).toBe(false);
    });

    it("counts a browser that shrinks the whole window for the keyboard", () => {
        start(null);
        el("field").focus();
        windowHeight(480);
        expect(open.value).toBe(true);
        windowHeight(844);
        expect(open.value).toBe(false);
    });

    it("never counts a checkbox, and comes back a moment after the field lost the focus", async () => {
        const vv = new FakeViewport();
        start(vv);
        tap("check");
        vv.set(500);
        await nextTick();
        expect(open.value).toBe(false);
        tap("field");
        expect(open.value).toBe(true);
        tap("send");
        expect(open.value).toBe(true);
        vi.advanceTimersByTime(KEYBOARD_SETTLE_MS);
        expect(open.value).toBe(false);
    });
});
