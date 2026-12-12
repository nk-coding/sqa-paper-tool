// Guard: "Show this line in the PDF" marks the line like a margin item (its LaTeX source matched
// along the words in the text layer, SyncTeX only as the region), not with SyncTeX's rough box.
import { describe, expect, it } from "vitest";
import { passageSegments } from "@/components/pdf/passageMatch";
import { cursorLineTarget } from "./reviewMark";

const SOURCE = "\\section{Intro}\nLLMs help architects \\cite{a}.\n\nSecond sentence here.";

describe("cursorLineTarget", () => {
    it("takes exactly the cursor's line as the passage, in the cursor tone", () => {
        const t = cursorLineTarget("main.tex", SOURCE, 2, -7);
        expect(t).toEqual({ path: "main.tex", from: 2, to: 2, text: "LLMs help architects \\cite{a}.", tone: "cursor", nonce: -7, wholeLine: true });
        expect(passageSegments(t!.text).join(" ")).toContain("LLMs help architects");
    });

    it("gives nothing for a blank line or a line past the end (the SyncTeX box is the fallback)", () => {
        expect(cursorLineTarget("main.tex", SOURCE, 3, -1)).toBeNull();
        expect(cursorLineTarget("main.tex", SOURCE, 99, -1)).toBeNull();
    });
});
