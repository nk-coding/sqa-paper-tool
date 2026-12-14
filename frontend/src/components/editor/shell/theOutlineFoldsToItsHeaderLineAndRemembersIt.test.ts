import { beforeEach, describe, expect, it } from "vitest";

import { loadPrefs, savePrefs } from "@/lib/writing/prefs";
import filesPanel from "./FilesPanel.vue?raw";
import outlinePanel from "../latex/OutlinePanel.vue?raw";

describe("the outline folds to its header line and remembers it", () => {
    beforeEach(() => localStorage.clear());

    it("starts open and keeps the choice per project", () => {
        expect(loadPrefs("p1").outlineOpen).toBe(true);
        savePrefs("p1", { outlineOpen: false });
        expect(loadPrefs("p1").outlineOpen).toBe(false);
        expect(loadPrefs("p2").outlineOpen).toBe(true);
    });

    it("collapses the outline panel to nothing and shows only its header line below the split", () => {
        expect(filesPanel).toMatch(/id="outline"[\s\S]*collapsible[\s\S]*:collapsed-size="0"/);
        expect(filesPanel).toMatch(/<\/ResizablePanelGroup>\s*<button\s+v-if="!outlineOpen"[\s\S]*data-outline-show/);
        expect(outlinePanel).toContain("data-outline-hide");
        expect(outlinePanel).toContain("emit('hide')");
    });
});
