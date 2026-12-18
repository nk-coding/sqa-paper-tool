// Guard (colorize.ts): Monaco's colorizer output becomes one HTML string per line, and its no-break
// spaces become plain ones, so the phone's file viewer can wrap long lines.
import { describe, expect, it } from "vitest";
import { splitColorized } from "./colorize";

describe("splitColorized", () => {
    it("gives one entry per line, without the trailing break", () => {
        const html = '<span><span class="mtk6">\\section</span></span><br/><span><span class="mtk1">a b</span></span><br/>';
        expect(splitColorized(html)).toEqual(['<span><span class="mtk6">\\section</span></span>', '<span><span class="mtk1">a b</span></span>']);
    });

    it("keeps an empty line in the middle", () => {
        expect(splitColorized("<span>a</span><br/><span></span><br/><span>b</span><br/>")).toHaveLength(3);
    });
});
