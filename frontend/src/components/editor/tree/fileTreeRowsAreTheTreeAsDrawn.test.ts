import { describe, expect, it } from "vitest";
import { buildTree } from "@/lib/writing/tree";
import type { EditorFile } from "@/lib/writing/types";
import rowSource from "./FileTreeNode.vue?raw";
import treeSource from "./FileTree.vue?raw";
import { guideLeft, rowOrder, TREE_GUIDE, TREE_STEP, treeIndent, visibleRows, type TreeRow } from "./treeContext";

const file = (path: string, kind: EditorFile["kind"] = "text"): EditorFile => ({
    id: path, path, kind, size: null, mime: null, generated: null, updated_at: "",
});

// a/ [b/ [c.tex], d.tex], main.tex
const tree = () => buildTree([file("a", "folder"), file("a/b/c.tex"), file("a/d.tex"), file("main.tex")]);
const ALL = new Set(["a", "a/b"]);
const drawn = (rows: TreeRow[]) => rows.map((r) => (r.kind === "node" ? `${r.node.path}@${r.depth}` : `new:${r.type}@${r.depth}`));

describe("the file tree's rows are the tree as drawn", () => {
    it("lays an open tree out top to bottom with its depth", () => {
        expect(drawn(visibleRows(tree(), ALL))).toEqual(["a@0", "a/b@1", "a/b/c.tex@2", "a/d.tex@1", "main.tex@0"]);
    });

    it("leaves out what a closed folder holds, however deep", () => {
        expect(drawn(visibleRows(tree(), new Set(["a/b"])))).toEqual(["a@0", "main.tex@0"]);
        expect(drawn(visibleRows(tree(), new Set(["a"])))).toEqual(["a@0", "a/b@1", "a/d.tex@1", "main.tex@0"]);
    });

    it("puts the row a new entry is named in last in its group, with the names it may not take", () => {
        const rows = visibleRows(tree(), ALL, { dir: "a/b", type: "text" });
        expect(drawn(rows)).toEqual(["a@0", "a/b@1", "a/b/c.tex@2", "new:text@2", "a/d.tex@1", "main.tex@0"]);
        expect(rows[3]).toMatchObject({ kind: "new", taken: ["c.tex"] });
    });

    it("names at the root after everything else", () => {
        const rows = visibleRows(tree(), new Set(), { dir: "", type: "folder" });
        expect(drawn(rows)).toEqual(["a@0", "main.tex@0", "new:folder@0"]);
        expect(rows[2]).toMatchObject({ taken: ["a", "main.tex"] });
    });

    it("gives an empty folder a row to name something in", () => {
        expect(drawn(visibleRows(buildTree([file("figs", "folder")]), new Set(["figs"]), { dir: "figs", type: "text" })))
            .toEqual(["figs@0", "new:text@1"]);
    });

    it("keys a row by its path, so it keeps its component when others open, and orders only nodes", () => {
        const rows = visibleRows(tree(), ALL, { dir: "", type: "text" });
        expect(rows.map((r) => r.key)).toEqual(["a", "a/b", "a/b/c.tex", "a/d.tex", "main.tex", "new"]);
        expect(rowOrder(rows)).toEqual(["a", "a/b", "a/b/c.tex", "a/d.tex", "main.tex"]);
    });
});

describe("the file tree's guides hang from the chevrons", () => {
    it("steps one icon per level and draws a level's guide through the middle of its folder's icon", () => {
        expect(treeIndent(1) - treeIndent(0)).toBe(TREE_STEP);
        expect(TREE_GUIDE * 2).toBe(TREE_STEP);
        expect(guideLeft(1)).toBe(treeIndent(0) + TREE_GUIDE);
        expect(guideLeft(3)).toBe(treeIndent(2) + TREE_GUIDE);
    });

    it("draws one guide per level a row hangs in, before the row so a highlight paints over it", () => {
        expect(treeSource).toMatch(/v-for="level in row\.depth"[\s\S]*?guideLeft\(level\)[\s\S]*?<FileTreeNode/);
    });
});

describe("a file tree row", () => {
    it("is one tab stop for the whole tree, the row carrying the focus path", () => {
        expect(rowSource).toMatch(/:tabindex="node\.path === tree\.focusPath\.value \? 0 : -1"/);
    });

    it("goes through press on a click, which opens a file or toggles a folder", () => {
        expect(rowSource).toMatch(/role="treeitem"[\s\S]*?@click="tree\.press\(node\)"/);
    });
});
