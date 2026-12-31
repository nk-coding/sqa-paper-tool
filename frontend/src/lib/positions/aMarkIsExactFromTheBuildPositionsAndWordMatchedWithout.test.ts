// @vitest-environment node
/**
 * Guards for exact PDF marks (lib/positions, reviewMark.markOf): with the build's positions the mark is
 * the passage itself — from the start's x to the line end, whole lines between, to the end's x on the
 * last line, clipped to the line boxes, also when TeX filed the text under a later line (a macro
 * argument) and across two columns — and needs no word matching; the cursor line uses its line's
 * edges. Without positions (pending, unavailable, an item the build does not know, a position on no
 * typeset line) the mark is today's SyncTeX region + word match. A finished position build makes a
 * pending answer be fetched again.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cursorLineTarget, markOf, spanOf, type MarkTarget } from "@/components/editor/pdf/reviewMark";
import { trimToText } from "@/components/pdf/markPainter";
import { forwardSearchRange, parseSyncTex } from "@/lib/synctex";
import { exactPages } from "./exact";
import { loadPositions, positionsChanged, positionsEpoch, type BuildPositions, type PdfPos } from "./load";

const PT = 65781.76;
const sp = (pt: number) => Math.round(pt * PT);

function hbox(tag: number, left: number, bottom: number, elements: [number, number][]): string[] {
    return [
        `(1,${tag}:${sp(left)},${sp(bottom)}:${sp(200)},${sp(8)},${sp(2)}`,
        ...elements.map(([line, x]) => `x1,${line}:${sp(x)},${sp(bottom)}`),
        ")",
    ];
}

/** Two columns (72–272, 300–500). Lines 3–5 sit in `\textcolor{black}{…}`: TeX filed their text under
 *  line 5 (none under 3 and 4); the paragraph runs from the left column's last line into the right one. */
const SYNCTEX = [
    "SyncTeX Version:1", "Input:1:./main.tex", "Output:pdf", "Magnification:1000", "Unit:1", "X Offset:0", "Y Offset:0",
    "Content:", "{1",
    `[1,1:${sp(72)},${sp(700)}:${sp(200)},${sp(600)},0`,
    ...hbox(2, 72, 100, [[2, 72], [2, 200]]),
    ...hbox(5, 72, 112, [[5, 80], [5, 230]]),
    ...hbox(5, 72, 124, [[5, 72], [5, 150]]),
    "]",
    `[1,1:${sp(300)},${sp(700)}:${sp(200)},${sp(600)},0`,
    ...hbox(5, 300, 100, [[5, 300], [5, 380]]),
    ...hbox(7, 300, 112, [[7, 300]]),
    "]",
    "}1", "Postamble:",
].join("\n");
const sync = parseSyncTex(SYNCTEX);
const pos = (x: number, y: number, page = 1): PdfPos => ({ page, x, y, h: 12 });

const target = (over: Partial<MarkTarget> = {}): MarkTarget => ({
    path: "main.tex", from: 4, to: 4, text: "Such advantage was mentioned.", tone: "claim", nonce: 1, ...over,
});

function positions(over: Partial<BuildPositions> = {}): BuildPositions {
    return {
        status: "ready",
        items: { a1: { start: pos(150, 112), end: pos(340, 100) } },
        sentences: [
            { path: "main.tex", line: 2, col: 0, side: "start", edge: true, pos: pos(72, 100) },
            { path: "main.tex", line: 2, col: 30, side: "end", edge: true, pos: pos(210, 100) },
            { path: "main.tex", line: 4, col: 0, side: "start", edge: true, pos: pos(90, 124) },
            { path: "main.tex", line: 4, col: 29, side: "end", edge: true, pos: pos(120, 124) },
        ],
        ...over,
    };
}

describe("a mark is exact from the build positions and word matched without", () => {
    it("runs from the start's x to the line end, whole lines between, to the end's x — across columns", () => {
        const m = markOf(sync, target({ anchorId: "a1" }), positions());
        expect(m?.exact).toBe(true);
        expect(m?.segments).toEqual([]);
        const rects = m!.pages[0].rects.map((r) => r.map((v) => Math.round(v)));
        expect(m!.pages.map((p) => p.page)).toEqual([1]);
        // Left column: from x=150 on the line of y=112 to the column edge, then the whole next line;
        // right column: its first line up to the end's x. The line above (y=100, x 72) is not marked.
        expect(rects).toEqual([[150, 104, 272, 114], [72, 116, 272, 126], [300, 92, 340, 102]]);
    });

    it("marks the cursor line by its line's edges, inside a macro argument filed under a later line", () => {
        const t = cursorLineTarget("main.tex", "x\ny\nz\nSuch advantage was mentioned.\n}", 4, -1)!;
        const m = markOf(sync, t, positions());
        expect(m?.exact).toBe(true);
        expect(m!.pages[0].rects.map((r) => [Math.round(r[0]), Math.round(r[2])])).toEqual([[90, 120]]);
    });

    it("finds a passage without an item by its exact start and end point", () => {
        const text = "\\begin{document}\n  Plain words on line two.  \n";
        expect(spanOf(text, 17, text.length)).toEqual({ start: { line: 2, col: 2 }, end: { line: 2, col: 26 } });
        const p = positions({ sentences: [
            { path: "main.tex", line: 2, col: 2, side: "start", edge: true, pos: pos(72, 100) },
            { path: "main.tex", line: 2, col: 26, side: "end", edge: true, pos: pos(210, 100) },
        ] });
        const m = markOf(sync, target({ from: 2, to: 2, span: spanOf(text, 17, text.length) }), p);
        expect(m?.exact).toBe(true);
        expect(m!.pages[0].rects.map((r) => [Math.round(r[0]), Math.round(r[2])])).toEqual([[72, 210]]);
    });

    it("falls back to the SyncTeX region and word matching without usable positions", () => {
        const region = forwardSearchRange(sync, "main.tex", 4, 4);
        for (const p of [null, positions({ status: "pending" }), positions({ status: "unavailable", items: {} }), positions({ items: {} })]) {
            const m = markOf(sync, target({ anchorId: "a1" }), p);
            expect(m?.exact).toBeUndefined();
            expect(m?.segments.join(" ")).toContain("Such advantage");
            expect(m?.pages).toEqual(region);
        }
        // A position on no typeset line of the passage (a stale or foreign build) is not trusted.
        expect(exactPages(sync, "main.tex", 4, 4, pos(150, 112), pos(340, 400))).toBeNull();
    });

    it("trims each exact box to the text on its line, never widening it", () => {
        const box = { left: 72, top: 100, right: 272, bottom: 112 };
        const items = [{ left: 90, top: 101, right: 200, bottom: 111 }, { left: 300, top: 101, right: 400, bottom: 111 }];
        expect(trimToText([box], items)).toEqual([{ ...box, left: 90, right: 200 }]);
        expect(trimToText([box], [])).toEqual([box]);
    });
});

describe("positions are fetched once and again after a position build finished", () => {
    afterEach(() => vi.unstubAllGlobals());

    it("re-fetches a pending answer after the positions event, and a final one, which a refresh may have replaced", async () => {
        const answers = [positions({ status: "pending", items: {}, sentences: [] }), positions(), positions({ items: { late: { start: pos(1, 2), end: pos(3, 2) } } })];
        const fetchMock = vi.fn(async () => new Response(JSON.stringify(answers.shift())));
        vi.stubGlobal("fetch", fetchMock);
        const url = "/api/projects/p/builds/7/positions";
        expect((await loadPositions(url))?.status).toBe("pending");
        expect((await loadPositions(url))?.status).toBe("pending");
        const epoch = positionsEpoch.value;
        positionsChanged();
        expect(positionsEpoch.value).toBe(epoch + 1);
        expect((await loadPositions(url))?.status).toBe("ready");
        expect((await loadPositions(url))?.items.late).toBeUndefined();
        expect(fetchMock).toHaveBeenCalledTimes(2);
        positionsChanged();
        expect((await loadPositions(url))?.items.late).toBeDefined();
        expect(fetchMock).toHaveBeenCalledTimes(3);
    });
});
