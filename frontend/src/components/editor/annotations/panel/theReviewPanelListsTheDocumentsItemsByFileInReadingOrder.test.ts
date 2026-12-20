import { afterEach, describe, expect, it } from "vitest";
import { nextTick } from "vue";
import { fileRanks, groupByFile, inReadingOrder } from "@/lib/annotations/reviewPanel";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import type { BuildPositions } from "@/lib/positions/load";
import { fakeReviewPanel } from "./fakeReviewPanel";

/** ADR 11 §2: rows by file in the order the build typesets them, then by place; orphans pinned. */
describe("the Review panel lists the document's items by file in reading order", () => {
    let stop = () => {};
    afterEach(() => stop());

    it("groups the document's rows by file, in reading order, and pins the orphaned ones", () => {
        const f = fakeReviewPanel({ scope: "document" });
        stop = f.stop;
        expect(f.panel.groups.value?.map((g) => [g.path, g.entries.map((e) => e.key)])).toEqual([
            ["chapters/intro.tex", ["t-intro"]],
            ["main.tex", ["s-main", "t-main"]],
        ]);
        expect(f.panel.sorted.value.orphaned.map((e) => e.key)).toEqual(["t-lost"]);
    });

    it("orders files as the build typesets them, the files it does not typeset after them by path", () => {
        const sentence = (path: string, page: number, y: number) => ({ path, line: 1, col: 0, side: "start", edge: true, pos: { page, x: 0, y, h: 10 } });
        const positions = { status: "ready", items: {}, sentences: [sentence("main.tex", 1, 100), sentence("main.tex", 1, 50), sentence("chapters/intro.tex", 2, 10)] } as BuildPositions;
        const ranks = fileRanks(positions);
        expect([...ranks]).toEqual([["main.tex", 0], ["chapters/intro.tex", 1]]);
        const e = (key: string, file: string, start: number) => ({ key, kind: "thread", item: { anchor: { file_id: file, start } } }) as unknown as MarginEntry;
        const path = (id: string | null) => ({ m: "main.tex", i: "chapters/intro.tex", z: "appendix.tex", a: "a.tex" })[id as "m"];
        const rows = inReadingOrder([e("z1", "z", 0), e("i1", "i", 5), e("m2", "m", 9), e("m1", "m", 1), e("a1", "a", 0)], path, new Set(), ranks);
        expect(rows.map((r) => r.key)).toEqual(["m1", "m2", "i1", "a1", "z1"]);
        expect(groupByFile(rows, path).map((g) => g.path)).toEqual(["main.tex", "chapters/intro.tex", "a.tex", "appendix.tex"]);
        expect(fileRanks({ ...positions, status: "pending" }).size).toBe(0);
    });

    it("opens the active file's group again when its tab becomes active", async () => {
        const f = fakeReviewPanel({ active: "main", scope: "document" });
        stop = f.stop;
        const { reviewMargin } = await import("@/lib/annotations/margin");
        reviewMargin.open = true;
        f.panel.folded.add("intro");
        f.activeFileId.value = "intro";
        await nextTick();
        expect(f.panel.folded.has("intro")).toBe(false);
        reviewMargin.open = false;
    });
});
