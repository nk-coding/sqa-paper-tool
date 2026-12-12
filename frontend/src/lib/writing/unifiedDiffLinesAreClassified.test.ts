import { describe, expect, it } from "vitest";
import { diffLines } from "./diff";

const DIFF = `diff --git a/main.tex b/main.tex
index 1..2 100644
--- a/main.tex
+++ b/main.tex
@@ -3,3 +3,3 @@ \\begin{document}
 Hello
-old line
+new line
 end
`;

describe("unified diff lines are classified", () => {
    it("tells headers, hunks, additions, deletions and context apart with line numbers", () => {
        const lines = diffLines(DIFF);
        expect(lines.map((l) => l.kind)).toEqual(["meta", "meta", "meta", "meta", "hunk", "ctx", "del", "add", "ctx"]);
        expect(lines[5]).toMatchObject({ text: "Hello", oldNo: 3, newNo: 3 });
        expect(lines[6]).toMatchObject({ text: "old line", oldNo: 4, newNo: null });
        expect(lines[7]).toMatchObject({ text: "new line", oldNo: null, newNo: 4 });
        expect(lines[8]).toMatchObject({ oldNo: 5, newNo: 5 });
    });
});
