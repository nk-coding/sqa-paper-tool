// Guard: the review margin (and the PDF review rail, which shares its width) is resized at its left
// edge: dragging left widens it, arrow keys step, double-click restores the initial width; the width
// stays within its bounds and is remembered in localStorage.
import { afterEach, describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import en from "@/i18n/locales/en/annotations";
import { MARGIN_WIDTH, clampMarginWidth, marginWidth, setMarginWidth } from "@/lib/annotations/marginWidth";
import { STORAGE_KEYS } from "@/lib/storageKeys";
import MarginResizeHandle from "./MarginResizeHandle.vue";

const handle = () =>
    mount(MarginResizeHandle, { global: { plugins: [createI18n({ legacy: false, locale: "en", messages: { en: { annotations: en } } })] }, attachTo: document.body });

afterEach(() => {
    setMarginWidth(MARGIN_WIDTH.initial);
    localStorage.clear();
    document.body.innerHTML = "";
});

describe("the review margin's width", () => {
    it("stays within its bounds", () => {
        expect(clampMarginWidth(10)).toBe(MARGIN_WIDTH.min);
        expect(clampMarginWidth(5000)).toBe(MARGIN_WIDTH.max);
        expect(clampMarginWidth(400.4)).toBe(400);
    });

    it("widens when its edge is dragged left and is remembered", async () => {
        const w = handle();
        await w.trigger("pointerdown", { button: 0, clientX: 500, pointerId: 1 });
        await w.trigger("pointermove", { clientX: 400, pointerId: 1 });
        await w.trigger("pointerup", { pointerId: 1 });
        expect(marginWidth.value).toBe(MARGIN_WIDTH.initial + 100);
        expect(localStorage.getItem(STORAGE_KEYS.marginWidth)).toBe(String(MARGIN_WIDTH.initial + 100));
        await w.trigger("pointermove", { clientX: 0, pointerId: 1 });
        expect(marginWidth.value).toBe(MARGIN_WIDTH.initial + 100);
    });

    it("steps with the arrow keys and goes back to the initial width on double-click", async () => {
        const w = handle();
        await w.trigger("keydown", { key: "ArrowLeft" });
        expect(marginWidth.value).toBe(MARGIN_WIDTH.initial + MARGIN_WIDTH.step);
        await w.trigger("keydown", { key: "ArrowRight" });
        await w.trigger("keydown", { key: "ArrowRight" });
        expect(marginWidth.value).toBe(MARGIN_WIDTH.initial - MARGIN_WIDTH.step);
        await w.trigger("dblclick");
        expect(marginWidth.value).toBe(MARGIN_WIDTH.initial);
        expect(w.attributes("role")).toBe("separator");
        expect(w.attributes("aria-label")).toBe("Resize the review margin");
    });
});
