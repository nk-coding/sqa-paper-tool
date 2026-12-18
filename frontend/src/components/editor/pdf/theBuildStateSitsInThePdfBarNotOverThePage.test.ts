// Guard: a running build (spinner) and a newer build than the one shown (its status pill) sit at the
// left end of the PDF's own bar, not floating over the page where they covered the text. The page
// controls stay centred beside it.
import { describe, expect, it } from "vitest";
import { h } from "vue";
import { mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { TooltipProvider } from "reka-ui";
import PdfToolbar from "@/components/pdf/PdfToolbar.vue";
import pane from "./PdfPane.vue?raw";
import buildState from "./PdfBuildState.vue?raw";

describe("the build state in the PDF pane", () => {
    it("is given to the viewer's bar, and the floating overlay keeps only notices", () => {
        const slot = pane.slice(pane.indexOf("<template #toolbar-status>"), pane.indexOf("<template #toolbar-actions"));
        expect(slot).toContain("<PdfBuildState");
        expect(buildState).toContain("<LoaderCircle");
        expect(buildState).toContain("<BuildStatusBadge");
        const overlay = pane.slice(pane.indexOf("pointer-events-none absolute"));
        expect(overlay).not.toMatch(/LoaderCircle|PdfBuildState|BuildStatus/);
    });

    it("sits in the bar's left column, the controls in the centre one", () => {
        const i18n = createI18n({ legacy: false, locale: "en", missingWarn: false, fallbackWarn: false });
        const w = mount(
            { render: () => h(TooltipProvider, () => h(PdfToolbar, { currentPage: 1, totalPages: 3, zoomPct: 100, searchOpen: false }, { status: () => h("span", { "data-status": "" }, "Compiling") })) },
            { global: { plugins: [i18n] } },
        );
        const bar = w.find("[data-testid=pdf-toolbar]");
        const [left, centre, right] = bar.element.children;
        expect(left.querySelector("[data-status]")).not.toBeNull();
        expect(centre.querySelectorAll("button").length).toBeGreaterThan(2);
        expect(right.children).toHaveLength(0);
        expect(bar.classes()).toContain("grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]");
    });
});
