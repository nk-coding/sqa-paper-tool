import { describe, expect, it } from "vitest";
import { diffEdit, foldEdit, foldEdits, type Change, type Edit, type FoldContext } from "./fold";

const TEXT = "The quick fox jumps.";

function ctx(caretBefore?: number): FoldContext {
    let n = 0;
    return { length: TEXT.length, slice: (a, b) => TEXT.slice(a, b), newKey: () => `k${++n}`, caretBefore };
}

/** Type `s` one key at a time at the caret, as the editor does. */
function typeAt(changes: Change[], at: number, s: string): { changes: Change[]; caret: number | null } {
    let caret: number | null = at;
    for (const ch of s) ({ changes, caret } = foldEdit(changes, { start: caret!, end: caret!, text: ch }, ctx(caret!)));
    return { changes, caret };
}

const backspace = (changes: Change[], caret: number) => foldEdit(changes, { start: caret - 1, end: caret, text: "" }, ctx(caret));
const del = (changes: Change[], caret: number) => foldEdit(changes, { start: caret, end: caret + 1, text: "" }, ctx(caret));
const view = (cs: Change[]) => cs.map(({ from, to, text }) => ({ from, to, text }));

describe("tracked typing", () => {
    it("keystrokes at one place become one insertion with the caret after it", () => {
        const at = TEXT.indexOf(" fox");
        const { changes, caret } = typeAt([], at, " brown");
        expect(view(changes)).toEqual([{ from: at, to: at, text: " brown" }]);
        expect(changes[0].key).toBe("k1");
        expect(caret).toBe(at);
    });

    it("Backspace takes characters off the own insertion and an emptied one vanishes", () => {
        const at = TEXT.indexOf(" fox");
        let { changes } = typeAt([], at, "ab");
        ({ changes } = backspace(changes, at));
        expect(view(changes)).toEqual([{ from: at, to: at, text: "a" }]);
        ({ changes } = backspace(changes, at));
        expect(changes).toEqual([]);
    });

    it("Backspace over accepted text grows one struck range leftwards and the caret moves with it", () => {
        const end = TEXT.indexOf(" fox");
        let changes: Change[] = [];
        let caret = end;
        for (let i = 0; i < 5; i++) ({ changes, caret } = backspace(changes, caret) as { changes: Change[]; caret: number });
        expect(view(changes)).toEqual([{ from: end - 5, to: end, text: "" }]);
        expect(caret).toBe(end - 5);
    });

    it("typing after deleting a word makes one replacement, not two changes", () => {
        const start = TEXT.indexOf("quick");
        let { changes, caret } = foldEdit([], { start, end: start + 5, text: "" }, ctx(start + 5));
        expect(caret).toBe(start);
        ({ changes, caret } = typeAt(changes, caret!, "slow"));
        expect(view(changes)).toEqual([{ from: start, to: start + 5, text: "slow" }]);
        expect(caret).toBe(start + 5);
    });

    it("typing over a selection replaces it and further keys extend that change", () => {
        const start = TEXT.indexOf("fox");
        let { changes, caret } = foldEdit([], { start, end: start + 3, text: "c" }, ctx(start + 3));
        ({ changes, caret } = typeAt(changes, caret!, "at"));
        expect(view(changes)).toEqual([{ from: start, to: start + 3, text: "cat" }]);
    });

    it("Delete at the start of an own struck range moves past it instead of deleting struck text", () => {
        const start = TEXT.indexOf("quick");
        let { changes } = foldEdit([], { start, end: start + 2, text: "" }, ctx(start + 2));
        ({ changes } = del(changes, start));
        expect(view(changes)).toEqual([{ from: start, to: start + 3, text: "" }]);
    });

    it("deleting across two own changes merges them and keeps the ghosts outside the range", () => {
        const a = TEXT.indexOf("quick");
        const b = TEXT.indexOf("jumps");
        let changes: Change[] = [{ key: "a", from: a, to: a, text: "very " }, { key: "b", from: b, to: b, text: "really " }];
        ({ changes } = foldEdit(changes, { start: a, end: b, text: "" }, ctx(b)));
        expect(view(changes)).toEqual([{ from: a, to: b, text: "very really " }]);
        changes = [{ key: "a", from: a, to: a + 5, text: "slow" }];
        ({ changes } = foldEdit(changes, { start: a - 1, end: a + 9, text: "X" }, ctx(a + 9)));
        expect(view(changes)).toEqual([{ from: a - 1, to: a + 9, text: "X" }]);
    });

    it("a change that ends up equal to the text it replaces vanishes", () => {
        const start = TEXT.indexOf("fox");
        let { changes, caret } = foldEdit([], { start, end: start + 3, text: "" }, ctx(start + 3));
        ({ changes } = typeAt(changes, caret!, "fox"));
        expect(changes).toEqual([]);
    });

    it("other changes are untouched and stay in document order", () => {
        const other: Change = { key: "x", from: 0, to: 3, text: "A" };
        const at = TEXT.indexOf("jumps");
        const { changes } = typeAt([other], at, "high");
        expect(view(changes)).toEqual([{ from: 0, to: 3, text: "A" }, { from: at, to: at, text: "high" }]);
    });

    it("a multi-cursor edit folds every range and leaves the caret alone", () => {
        const edits: Edit[] = [{ start: 0, end: 0, text: "1" }, { start: 4, end: 4, text: "2" }];
        const out = foldEdits([], edits, ctx());
        expect(view(out.changes)).toEqual([{ from: 0, to: 0, text: "1" }, { from: 4, to: 4, text: "2" }]);
        expect(out.caret).toBeNull();
    });

    it("the diff of two texts is the one edit between their common ends", () => {
        expect(diffEdit("abcdef", "abXYef")).toEqual({ start: 2, end: 4, text: "XY" });
        expect(diffEdit("abc", "abc")).toEqual({ start: 3, end: 3, text: "" });
        expect(diffEdit("aaa", "aaaa")).toEqual({ start: 3, end: 3, text: "a" });
    });
});
