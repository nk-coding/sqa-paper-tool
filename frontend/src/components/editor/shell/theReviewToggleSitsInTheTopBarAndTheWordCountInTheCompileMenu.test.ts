// Guard (ADR 5 §3, §5, §7): the review margin's toggle sits in the editor top bar beside the layout
// switch in every layout (counting the whole document in the PDF layout), not in the tab strip; the
// PDF layout shows the rail beside the PDF (not while the PDF is open in a window of its own: then the
// layout shown is Source); the word count is in the Compile menu, not the top bar.
import { describe, expect, it } from "vitest";
import tabs from "./EditorTabs.vue?raw";
import toolbar from "./EditorToolbar.vue?raw";
import compileMenu from "./CompileMenu.vue?raw";
import pane from "../pdf/PdfPane.vue?raw";
import margin from "../annotations/ReviewMargin.vue?raw";

describe("the editor's top bar", () => {
    it("holds the review toggle after the layout switch, for every layout", () => {
        const at = toolbar.indexOf("<ReviewToggle");
        expect(at).toBeGreaterThan(toolbar.indexOf("<Segmented"));
        expect(toolbar.slice(at, toolbar.indexOf("/>", at))).toContain(`:document="session.shownLayout.value === 'pdf'"`);
        expect(toolbar).not.toMatch(/<ReviewToggle[^>]*v-if/);
        expect(tabs).not.toContain("ReviewToggle");
    });

    it("has no word count; the Compile menu opens it", () => {
        expect(toolbar).not.toMatch(/WordCount/);
        expect(compileMenu).toContain('data-testid="word-count-item"');
        expect(compileMenu).toContain('<WordCountDialog v-model:open="wordsOpen" />');
    });
});

describe("the PDF pane", () => {
    it("shows the review rail beside the PDF in the PDF layout while the margin is on", () => {
        expect(pane).toContain(`session.layout.value === "pdf" && !detached.value && reviewMargin.open`);
        expect(pane).toMatch(/<ReviewMargin :file-id="null" :pdf="rail" \/>/);
    });

    it("offers Show in source on the focused card of that rail, and only there", () => {
        const button = margin.slice(margin.lastIndexOf("<Button", margin.indexOf("data-show-in-source")), margin.indexOf("</Button>", margin.indexOf("data-show-in-source")));
        expect(button).toContain(`v-if="pdf && p.id === focusKey"`);
        expect(button).toContain("a.reveal(p.entry.kind, p.id, p.entry.item.anchor)");
    });
});
