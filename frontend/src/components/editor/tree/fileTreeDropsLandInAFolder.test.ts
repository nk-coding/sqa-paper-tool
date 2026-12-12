import { describe, expect, it } from "vitest";
import { buildTree, treeIndex } from "@/lib/writing/tree";
import type { EditorFile } from "@/lib/writing/types";
import { canMoveInto, carriesFiles, dropDirOf, inDropTarget } from "./treeContext";

const file = (path: string, kind: EditorFile["kind"] = "text", generated: string | null = null): EditorFile => ({
    id: path, path, kind, size: null, mime: null, generated, updated_at: "",
});

const byPath = treeIndex(buildTree([
    file("sections", "folder"), file("sections/intro.tex"), file("sections/sub/deep.tex"), file("main.tex"), file("sqa-refs.bib", "text", "sqa-refs"),
]));
const node = (path: string) => byPath.get(path)!;

describe("a drop on the file tree lands in a folder", () => {
    it("lands in a folder dropped on, and in the folder of a file dropped on", () => {
        expect(dropDirOf(node("sections"))).toBe("sections");
        expect(dropDirOf(node("sections/intro.tex"))).toBe("sections");
        expect(dropDirOf(node("main.tex"))).toBe("");
    });

    it("moves a row into another folder, not where it already is and not into itself", () => {
        expect(canMoveInto(node("main.tex"), "sections")).toBe(true);
        expect(canMoveInto(node("sections/intro.tex"), "")).toBe(true);
        expect(canMoveInto(node("main.tex"), "")).toBe(false);
        expect(canMoveInto(node("sections"), "sections/sub")).toBe(false);
        expect(canMoveInto(node("sections"), "sections")).toBe(false);
    });

    it("does not move a generated file or a folder that only exists through its files", () => {
        expect(canMoveInto(node("sqa-refs.bib"), "sections")).toBe(false);
        expect(canMoveInto(node("sections/sub"), "")).toBe(false);
        expect(canMoveInto(null, "sections")).toBe(false);
    });

    it("lights up everything inside the target folder, and no row for the root", () => {
        expect(inDropTarget("sections", "sections")).toBe(true);
        expect(inDropTarget("sections/sub/deep.tex", "sections")).toBe(true);
        expect(inDropTarget("main.tex", "sections")).toBe(false);
        expect(inDropTarget("main.tex", "")).toBe(false);
        expect(inDropTarget("main.tex", null)).toBe(false);
    });

    it("knows a desktop upload from a row dragged about inside the tree", () => {
        const drag = (types: string[]) => ({ dataTransfer: { types } }) as unknown as DragEvent;
        expect(carriesFiles(drag(["Files"]))).toBe(true);
        expect(carriesFiles(drag(["text/plain"]))).toBe(false);
        expect(carriesFiles({} as DragEvent)).toBe(false);
    });
});
