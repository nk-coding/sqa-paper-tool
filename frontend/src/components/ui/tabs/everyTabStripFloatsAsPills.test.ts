import { describe, expect, it } from "vitest";
import editorTabs from "@/components/editor/shell/EditorTabs.vue?raw";
import { TAB_PILL, tabKeyTarget } from "./pill";
import listSource from "./TabsList.vue?raw";
import triggerSource from "./TabsTrigger.vue?raw";

describe("every tab strip floats as pills on its band", () => {
    it("draws the editor's file tabs and every Tabs switch from the one pill", () => {
        for (const source of [editorTabs, triggerSource]) expect(source).toContain("TAB_PILL");
        for (const source of [editorTabs, listSource]) expect(source).toContain("TAB_STRIP");
    });

    it("never joins a tab to the surface below: no top-only rounding, no bottom-aligned strip", () => {
        expect(editorTabs).not.toMatch(/rounded-t-/);
        expect(editorTabs).not.toMatch(/items-end/);
        expect(TAB_PILL).toMatch(/\brounded-md\b/);
    });

    it("marks the active pill by fill, edge and text, never by a bar", () => {
        expect(TAB_PILL).toContain("data-[state=active]:bg-tab-active");
        expect(TAB_PILL).toContain("var(--tab-edge)");
        expect(TAB_PILL).toContain("data-[state=active]:text-foreground");
        expect(TAB_PILL).not.toMatch(/border-[btlr]-|before:|after:/);
    });

    it("keeps the strip on a band as tall as the other panel headers", () => {
        expect(editorTabs).toMatch(/class="flex h-10 shrink-0 items-center bg-tab-band"/);
    });

    it("steps through the tabs with the arrows, wrapping, and jumps with Home and End", () => {
        expect(tabKeyTarget("ArrowRight", 2, 3)).toBe(0);
        expect(tabKeyTarget("ArrowLeft", 0, 3)).toBe(2);
        expect(tabKeyTarget("Home", 2, 3)).toBe(0);
        expect(tabKeyTarget("End", 0, 3)).toBe(2);
        expect(tabKeyTarget("a", 0, 3)).toBeNull();
        expect(tabKeyTarget("ArrowRight", 0, 0)).toBeNull();
    });
});
