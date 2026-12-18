/**
 * Selecting text on a PDF page (reader and compiled preview): the selection is the code editor's
 * blue, strong enough to read on the page — which stays white in the dark theme too, so the
 * colour is the same in both (a primary-derived tint was near-black grey in light and near-white,
 * invisible, in dark). The bar of actions sits above the selected lines when there is room and
 * flips below otherwise, never over them. A drag that leaves the text for blank page ends the
 * selection at the nearest text instead of the page's end (pdf.js's end-of-content box).
 */
import { describe, expect, it } from "vitest";
import { defineComponent, h, nextTick, ref } from "vue";
import { mount } from "@vue/test-utils";
import page from "./PdfPage.vue?raw";
import { SELECTION_BAR_GAP, selectionBarPlace } from "./selection";
import { END_OF_CONTENT, useTextLayerSelecting } from "./textLayerEnd";

const stage = { width: 800, height: 600 };
const bar = { width: 300, height: 32 };
const line = (top: number, left = 100, right = 500) => ({ top, bottom: top + 14, left, right });

describe("the selection colour on a PDF page", () => {
    it("is the paper selection token (index.css, the same in both themes), not a tint of --primary", () => {
        const rule = /\.pdf-text-layer ::selection \{([^}]*)\}/.exec(page)?.[1] ?? "";
        expect(rule).toMatch(/background: var\(--paper-selection\);/);
        expect(rule).not.toContain("--primary");
    });
});

describe("the selection bar", () => {
    it("sits above the first selected line when there is room", () => {
        const lines = [line(200), line(216, 100, 300)];
        const at = selectionBarPlace(lines, stage, bar);
        expect(at.side).toBe("top");
        expect(at.y + bar.height).toBe(200 - SELECTION_BAR_GAP);
        expect(at.x).toBe((100 + 500) / 2 - bar.width / 2);
    });

    it("flips below the last line at the top of the view, and stays inside the stage", () => {
        const lines = [line(10, 0, 120), line(26, 0, 60)];
        const at = selectionBarPlace(lines, stage, bar);
        expect(at.side).toBe("bottom");
        expect(at.y).toBe(40 + SELECTION_BAR_GAP);
        expect(at.x).toBe(SELECTION_BAR_GAP);
    });

    it("on a phone sits below the selection (the system's own menu is above it), above only at the bottom", () => {
        const lines = [line(200), line(216, 100, 300)];
        const below = selectionBarPlace(lines, stage, bar, "bottom");
        expect(below.side).toBe("bottom");
        expect(below.y).toBe(230 + SELECTION_BAR_GAP);
        const low = [line(stage.height - 30)];
        expect(selectionBarPlace(low, stage, bar, "bottom").side).toBe("top");
    });
});

describe("a drag over blank page", () => {
    it("meets the layer's end box, which covers the layer only while a selection is being made", async () => {
        const layer = ref<HTMLElement | null>(null);
        let end: { appendEnd: () => void } | null = null;
        const Host = defineComponent(() => {
            end = useTextLayerSelecting(layer);
            return () => h("div", { ref: layer, class: "pdf-text-layer" }, [h("span", "text")]);
        });
        const w = mount(Host, { attachTo: document.body });
        await nextTick();
        end!.appendEnd();
        expect((layer.value!.lastElementChild as HTMLElement).className).toBe(END_OF_CONTENT);
        layer.value!.dispatchEvent(new Event("pointerdown"));
        expect(layer.value!.classList.contains("selecting")).toBe(true);
        document.dispatchEvent(new Event("pointerup"));
        expect(layer.value!.classList.contains("selecting")).toBe(false);
        expect(page).toMatch(/\.pdf-text-layer\.selecting > \.endOfContent \{\s*top: 0;/);
        w.unmount();
    });
});
