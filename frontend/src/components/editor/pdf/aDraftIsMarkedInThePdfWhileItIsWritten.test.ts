import { describe, expect, it } from "vitest";
import { markTarget, type MarkSource } from "./reviewMark";

const TEXT = "\\section{Intro}\nFirst sentence here.\nSecond one, longer.\n";
const start = TEXT.indexOf("Second");

function source(over: Partial<MarkSource>): MarkSource {
    return { focus: null, threads: [], claims: [], suggestions: [], liveRange: () => null, ...over };
}

describe("a draft is marked in the PDF while it is written", () => {
    const draft = { kind: "comment" as const, range: { file_id: "f1", start, end: start + "Second one".length }, path: "main.tex" };

    it("marks the draft's passage in the comment tone, one nonce per draft", () => {
        const t = markTarget(source({ draft }), () => TEXT);
        expect(t).toMatchObject({ path: "main.tex", from: 3, to: 3, text: "Second one", tone: "thread" });
        expect(t!.span).toEqual({ start: { line: 3, col: 0 }, end: { line: 3, col: 10 } });
        expect(markTarget(source({ draft }), () => TEXT)!.nonce).toBe(t!.nonce);
        expect(markTarget(source({ draft: { ...draft } }), () => TEXT)!.nonce).not.toBe(t!.nonce);
    });

    it("gives way to a focused item, and is nothing while its file is not open", () => {
        const thread = { id: "t1", anchor: { id: "a1", file_id: "f1", path: "main.tex", start: 0, end: 5, state: "ok" } };
        const focused = source({ draft, threads: [thread as never], focus: { kind: "thread", id: "t1", nonce: 3 } });
        expect(markTarget(focused, () => TEXT)).toMatchObject({ anchorId: "a1", nonce: 3 });
        expect(markTarget(source({ draft }), () => null)).toBeNull();
    });
});
