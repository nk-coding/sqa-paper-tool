// @vitest-environment node
// Guard (ADR 5 §6.1): the review items marked faintly in the PDF are handed to each page as its part of
// them, and the item under the pointer is the one with the smallest box there, so a comment on a few
// words inside a claim's sentence can still be hovered and clicked.
import { describe, expect, it } from "vitest";
import { itemMarksByPage, markKeyAt, type ItemMark } from "./mark";

const box = (left: number, top: number, right: number, bottom: number) => ({ left, top, right, bottom });

describe("item marks in the PDF", () => {
    it("are grouped per page, pages without boxes left out", () => {
        const marks: ItemMark[] = [
            { key: "t1", tone: "thread", segments: ["a"], pages: [{ page: 1, rects: [[1, 2, 3, 4]] }, { page: 2, rects: [] }] },
            { key: "c1", tone: "claim", segments: [], exact: true, pages: [{ page: 1, rects: [[5, 6, 7, 8]] }, { page: 3, rects: [[0, 0, 1, 1]] }] },
        ];
        const byPage = itemMarksByPage(marks);
        expect([...byPage.keys()]).toEqual([1, 3]);
        expect(byPage.get(1)!.map((m) => m.key)).toEqual(["t1", "c1"]);
        expect(byPage.get(3)![0]).toEqual({ key: "c1", rects: [[0, 0, 1, 1]], tone: "claim", segments: [], exact: true });
    });

    it("under the pointer is the smallest box containing it, or none", () => {
        const hits = [
            { key: "claim", box: box(0, 0, 400, 14) },
            { key: "comment", box: box(120, 0, 180, 14) },
            { key: "claim", box: box(0, 16, 300, 30) },
        ];
        expect(markKeyAt(hits, 150, 7)).toBe("comment");
        expect(markKeyAt(hits, 50, 7)).toBe("claim");
        expect(markKeyAt(hits, 50, 20)).toBe("claim");
        expect(markKeyAt(hits, 350, 20)).toBeNull();
        expect(markKeyAt([], 1, 1)).toBeNull();
    });
});
