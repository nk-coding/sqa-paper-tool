// @vitest-environment node
import { describe, expect, it } from "vitest";
import { columnBySurroundingText, forwardSearch, gunzipText, inverseSearch, parseSyncTex } from "./index";

/** 1 PDF point in synctex scaled points. */
const PT = 65781.76;
const sp = (pt: number) => Math.round(pt * PT);

/** A one-page document: main.tex lines 10 and 20 around one line of sections/intro.tex. */
const SYNCTEX = [
    "SyncTeX Version:1",
    "Input:1:./main.tex",
    "Input:2:./sections/intro.tex",
    "Output:pdf",
    "Magnification:1000",
    "Unit:1",
    "X Offset:0",
    "Y Offset:0",
    "Content:",
    "!120",
    "{1",
    `[1,1:${sp(72)},${sp(72)}:${sp(400)},${sp(600)},0`,
    `(1,10:${sp(72)},${sp(72)}:${sp(400)},${sp(10)},0`,
    `x1,10:${sp(72)},${sp(72)}`,
    `g1,10:${sp(100)},${sp(72)}`,
    `k1,10:${sp(110)},${sp(72)}:${sp(3)}`,
    ")",
    `(2,5:${sp(72)},${sp(144)}:${sp(400)},${sp(10)},0`,
    `x2,5:${sp(72)},${sp(144)}`,
    ")",
    `(1,20:${sp(72)},${sp(216)}:${sp(400)},${sp(10)},0`,
    `x1,20:${sp(72)},${sp(216)}`,
    ")",
    "]",
    "}1",
    "Postamble:",
].join("\n");

describe("synctex maps source lines and PDF positions", () => {
    const sync = parseSyncTex(SYNCTEX);

    it("parses input files, pages and the elements of every line", () => {
        expect(sync.files["2"].path).toBe("./sections/intro.tex");
        expect(sync.numberPages).toBe(1);
        expect(Object.keys(sync.pages)).toEqual(["1"]);
        expect(sync.hBlocks).toHaveLength(3);
        const line10 = sync.blockNumberLine["./main.tex"][10][1];
        expect(line10.map((b) => b.type)).toEqual(["x", "g", "k"]);
        expect(line10[0].left).toBeCloseTo(72, 3);
        expect(line10[0].height).toBeCloseTo(10, 3);
    });

    it("finds the PDF position of a source line by its project-relative path", () => {
        const pos = forwardSearch(sync, "sections/intro.tex", 5);
        expect(pos?.page).toBe(1);
        expect(pos?.y).toBeCloseTo(144, 3);
        const [x0, y0, x1, y1] = pos!.rect;
        expect(x0).toBeCloseTo(72, 3);
        expect(y1).toBeCloseTo(144, 3);
        expect(y1 - y0).toBeGreaterThan(0);
        expect(x1).toBeGreaterThan(x0);
    });

    it("interpolates a line between two lines that have boxes", () => {
        expect(forwardSearch(sync, "main.tex", 15)?.y).toBeCloseTo(144, 3);
        expect(forwardSearch(sync, "main.tex", 10)?.y).toBeCloseTo(72, 3);
    });

    it("answers null for a file that is not in the document", () => {
        expect(forwardSearch(sync, "other.tex", 1)).toBeNull();
    });

    it("finds the source line under a point on the page", () => {
        expect(inverseSearch(sync, 1, 80, 214)).toEqual({ input: "main.tex", line: 20 });
        expect(inverseSearch(sync, 1, 75, 142)).toEqual({ input: "sections/intro.tex", line: 5 });
        expect(inverseSearch(sync, 2, 75, 142)).toBeNull();
    });

    it("refines the column with the text around the click", () => {
        const line = "The quick brown fox jumps over the lazy dog.";
        expect(columnBySurroundingText(line, "The quick ", "brown fox")).toBe(10);
        expect(columnBySurroundingText(line, "", "lazy dog")).toBe(35);
        expect(columnBySurroundingText(line, "nothing", "here at all")).toBeNull();
    });

    it("reads gzip and plain synctex bytes alike", async () => {
        const gz = new Blob([SYNCTEX]).stream().pipeThrough(new CompressionStream("gzip"));
        expect(await gunzipText(new Uint8Array(await new Response(gz).arrayBuffer()))).toBe(SYNCTEX);
        expect(await gunzipText(new TextEncoder().encode("plain"))).toBe("plain");
    });
});
