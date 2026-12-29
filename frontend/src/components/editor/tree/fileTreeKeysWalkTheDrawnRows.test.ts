import { describe, expect, it } from "vitest";
import { buildTree, treeIndex } from "@/lib/writing/tree";
import type { EditorFile } from "@/lib/writing/types";
import { arrowLeft, arrowRight, rowOrder, stepTo, typeAheadTarget, visibleRows } from "./treeContext";

const file = (path: string, kind: EditorFile["kind"] = "text"): EditorFile => ({
    id: path, path, kind, size: null, mime: null, generated: null, updated_at: "",
});

const nodes = buildTree([file("sections/intro.tex"), file("sections/setup.tex"), file("empty", "folder"), file("main.tex"), file("macros.sty")]);
const byPath = treeIndex(nodes);
const node = (path: string) => byPath.get(path)!;
const rows = visibleRows(nodes, new Set(["sections", "empty"]));
const order = rowOrder(rows);

describe("the file tree's keys walk the rows as drawn", () => {
    it("steps up and down, clamped at both ends rather than wrapped", () => {
        expect(order).toEqual(["empty", "sections", "sections/intro.tex", "sections/setup.tex", "macros.sty", "main.tex"]);
        expect(stepTo(order, "sections", 1)).toBe("sections/intro.tex");
        expect(stepTo(order, "sections/intro.tex", -1)).toBe("sections");
        expect(stepTo(order, "main.tex", 1)).toBe("main.tex");
        expect(stepTo(order, "empty", -1)).toBe("empty");
    });

    it("starts at the first row when no row has the keyboard yet", () => {
        expect(stepTo(order, null, 1)).toBe("empty");
        expect(stepTo(order, "gone.tex", 1)).toBe("empty");
        expect(stepTo([], null, 1)).toBeNull();
    });

    it("opens a closed folder on Right, and goes into an open one on the second press", () => {
        expect(arrowRight(node("sections"), false)).toEqual({ kind: "open", path: "sections" });
        expect(arrowRight(node("sections"), true)).toEqual({ kind: "focus", path: "sections/intro.tex" });
        expect(arrowRight(node("empty"), true)).toBeNull();
        expect(arrowRight(node("main.tex"), false)).toBeNull();
    });

    it("closes an open folder on Left, and from anything else goes out to its folder", () => {
        expect(arrowLeft(node("sections"), true)).toEqual({ kind: "close", path: "sections" });
        expect(arrowLeft(node("sections/setup.tex"), false)).toEqual({ kind: "focus", path: "sections" });
        expect(arrowLeft(node("main.tex"), false)).toBeNull();
    });

    it("jumps to the next row starting with a typed letter and walks on when it is typed again", () => {
        expect(typeAheadTarget(rows, null, "m")).toBe("macros.sty");
        expect(typeAheadTarget(rows, "macros.sty", "m")).toBe("main.tex");
        expect(typeAheadTarget(rows, "main.tex", "m")).toBe("macros.sty");
    });

    it("narrows on a longer prefix instead of jumping on, ignoring case", () => {
        expect(typeAheadTarget(rows, "macros.sty", "MAI")).toBe("main.tex");
        expect(typeAheadTarget(rows, "sections", "se")).toBe("sections");
        expect(typeAheadTarget(rows, null, "zz")).toBeNull();
    });
});
