import { describe, expect, it } from "vitest";
import type { Turn } from "@/lib/chatTypes";
import { assembleContext, fileLabel, paperContext, selectionContext, type EditorLike, type SelectionLike } from "./context";
import { liveTurn, replayTurn } from "./reduce";
import { turnSuggestions } from "./suggestions";

function sel(startLineNumber: number, startColumn: number, endLineNumber: number, endColumn: number): SelectionLike {
    return {
        startLineNumber, startColumn, endLineNumber, endColumn,
        isEmpty: () => startLineNumber === endLineNumber && startColumn === endColumn,
    };
}
function editor(s: SelectionLike, text = "We use X."): EditorLike {
    return { getSelection: () => s, getModel: () => ({ getValueInRange: () => text }) };
}

describe("the chat dock's context", () => {
    it("reads the file and the selected lines of the editor", () => {
        expect(selectionContext(editor(sel(3, 1, 5, 4)), "sections/intro.tex")).toEqual({
            file: "sections/intro.tex", selection: { start_line: 3, end_line: 5, text: "We use X." },
        });
        // A selection that ends at the start of a line does not count that line (VS Code).
        expect(selectionContext(editor(sel(3, 1, 6, 1)), "a.tex")?.selection?.end_line).toBe(5);
        expect(selectionContext(editor(sel(7, 2, 7, 2)), "a.tex")).toEqual({
            file: "a.tex", selection: { start_line: 7, end_line: 7, text: "" },
        });
        expect(selectionContext(null, "a.tex")).toBeNull();
        expect(selectionContext(editor(sel(1, 1, 1, 3)), null)).toBeNull();
    });

    it("sends the chips that are on, a pinned selection replacing the editor's", () => {
        const file = selectionContext(editor(sel(3, 1, 5, 4)), "intro.tex")!;
        const paper = paperContext("p1", "fig:3")!;
        const pinned = { file: "intro.tex", selection: { start_line: 9, end_line: 9, text: "Pinned." } };
        expect(assembleContext([{ kind: "file", context: file, on: true }, { kind: "paper", context: paper, on: true }]))
            .toEqual({ ...file, paper_id: "p1", item_key: "fig:3" });
        expect(assembleContext([{ kind: "file", context: file, on: false }, { kind: "paper", context: paper, on: true }]))
            .toEqual({ paper_id: "p1", item_key: "fig:3" });
        expect(assembleContext([{ kind: "pinned", context: pinned, on: true }, { kind: "file", context: file, on: true }]))
            .toEqual(pinned);
        expect(assembleContext([{ kind: "file", context: file, on: false }])).toBeUndefined();
        expect(paperContext("p1")).toEqual({ paper_id: "p1" });
        expect(paperContext(null)).toBeNull();
    });

    it("labels a chip by file name and line range", () => {
        expect(fileLabel({ file: "sections/intro.tex", selection: { start_line: 3, end_line: 5, text: "x" } })).toBe("intro.tex:3–5");
        expect(fileLabel({ file: "main.tex", selection: { start_line: 7, end_line: 7, text: "x" } })).toBe("main.tex:7");
        expect(fileLabel({ file: "main.tex", selection: { start_line: 7, end_line: 7, text: "" } })).toBe("main.tex");
    });
});

describe("edits the agent proposed in a turn", () => {
    it("come from the live suggestion events", () => {
        const { turn } = replayTurn([
            { type: "session", chat_id: "c", turn_id: "t1" },
            { type: "suggestion", id: "s1", path: "main.tex", status: "pending", turn_id: "t1" },
        ], liveTurn("q"));
        expect(turnSuggestions(turn, [])).toEqual([{ id: "s1", path: "main.tex" }]);
    });

    it("come from the stored propose_edit steps, matched to the project's suggestions", () => {
        const turn: Turn = {
            ...liveTurn("q", "t1"), status: "done",
            steps: [
                { kind: "tool", id: "a", name: "propose_edit", status: "done", args: { path: "main.tex" } },
                { kind: "tool", id: "b", name: "propose_edit", status: "done", args: { path: "intro.tex" } },
                { kind: "tool", id: "c", name: "propose_edit", status: "error", args: { path: "x.tex" } },
            ],
        };
        const known = [{ id: "s9", turn_id: "t1", anchor: { path: "main.tex" } }];
        expect(turnSuggestions(turn, known)).toEqual([{ id: "s9", path: "main.tex" }, { id: null, path: "intro.tex" }]);
    });
});
