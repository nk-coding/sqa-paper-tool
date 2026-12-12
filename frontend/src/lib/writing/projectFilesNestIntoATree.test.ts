import { describe, expect, it } from "vitest";
import type { EditorFile } from "./types";
import { buildTree, dirName, findByPath, isValidPath, joinPath, movedPath, previewKind } from "./tree";

const file = (path: string, kind: EditorFile["kind"] = "text"): EditorFile => ({
    id: path, path, kind, size: null, mime: null, generated: null, updated_at: "",
});

describe("project files nest into a tree", () => {
    it("puts folders first, then files, each by name, and creates implied folders", () => {
        const tree = buildTree([file("main.tex"), file("sections/b.tex"), file("sections/a.tex"), file("figs", "folder"), file("abstract.tex")]);
        expect(tree.map((n) => n.name)).toEqual(["figs", "sections", "abstract.tex", "main.tex"]);
        const sections = tree[1];
        expect(sections.isFolder).toBe(true);
        expect(sections.file).toBeNull();
        expect(sections.children.map((n) => n.path)).toEqual(["sections/a.tex", "sections/b.tex"]);
        expect(tree[0].file?.kind).toBe("folder");
    });

    it("nests deep paths below their parents", () => {
        const [a] = buildTree([file("a/b/c/d.tex")]);
        expect(a.children[0].children[0].children[0].path).toBe("a/b/c/d.tex");
    });

    it("computes the target of a drag move and refuses moves into itself", () => {
        expect(movedPath("sections/a.tex", "")).toBe("a.tex");
        expect(movedPath("a.tex", "sections")).toBe("sections/a.tex");
        expect(movedPath("sections/a.tex", "sections")).toBeNull();
        expect(movedPath("sections", "sections/sub")).toBeNull();
    });

    it("joins, splits and validates paths", () => {
        expect(joinPath("", "/x.tex")).toBe("x.tex");
        expect(joinPath("a", "b.tex")).toBe("a/b.tex");
        expect(dirName("a/b/c.tex")).toBe("a/b");
        expect(isValidPath("a/b.tex")).toBe(true);
        expect(isValidPath("a/../b.tex")).toBe(false);
        expect(isValidPath("a//b")).toBe(false);
    });

    it("previews images and PDFs instead of editing them", () => {
        expect(previewKind({ path: "fig.PNG", mime: null, kind: "binary" })).toBe("image");
        expect(previewKind({ path: "x", mime: "application/pdf", kind: "binary" })).toBe("pdf");
        expect(previewKind({ path: "main.tex", mime: "text/x-tex", kind: "text" })).toBe("none");
    });

    it("finds the file an absolute or ./-prefixed path names", () => {
        const files = [file("main.tex"), file("sections/main.tex"), file("sections", "folder")];
        expect(findByPath(files, "./main.tex")?.path).toBe("main.tex");
        expect(findByPath(files, "/work/abc/sections/main.tex")?.path).toBe("sections/main.tex");
        expect(findByPath(files, "sections")).toBeNull();
    });
});
