/**
 * Pure helpers for project paths and the file tree (no Vue, unit-tested).
 * Paths are project-relative with "/" separators and no leading slash.
 */
import type { EditorFile } from "./types";

export interface TreeNode {
    name: string;
    path: string;
    /** The file row behind this node; folders implied only by their children have none. */
    file: EditorFile | null;
    isFolder: boolean;
    children: TreeNode[];
}

export function baseName(path: string): string {
    const i = path.lastIndexOf("/");
    return i < 0 ? path : path.slice(i + 1);
}

export function dirName(path: string): string {
    const i = path.lastIndexOf("/");
    return i < 0 ? "" : path.slice(0, i);
}

export function joinPath(dir: string, name: string): string {
    const clean = name.replace(/^\/+|\/+$/g, "");
    return dir ? `${dir}/${clean}` : clean;
}

export function extension(path: string): string {
    const name = baseName(path);
    const i = name.lastIndexOf(".");
    return i <= 0 ? "" : name.slice(i + 1).toLowerCase();
}

const IMAGE_EXT = new Set(["png", "jpg", "jpeg", "gif", "svg", "webp", "bmp"]);
const LATEX_EXT = new Set(["tex", "sty", "cls", "bib", "bbx", "cbx", "dtx", "ltx"]);

export type PreviewKind = "image" | "pdf" | "none";

export function previewKind(file: Pick<EditorFile, "path" | "mime" | "kind">): PreviewKind {
    const ext = extension(file.path);
    if (file.mime?.startsWith("image/") || IMAGE_EXT.has(ext)) return "image";
    if (file.mime === "application/pdf" || ext === "pdf") return "pdf";
    return "none";
}

export function isLatexFile(path: string): boolean {
    return LATEX_EXT.has(extension(path));
}

/** Whether a path is `dir` itself or lies inside it. */
export function isInside(path: string, dir: string): boolean {
    return path === dir || path.startsWith(`${dir}/`);
}

function sortNodes(nodes: TreeNode[]): void {
    nodes.sort((a, b) => (a.isFolder !== b.isFolder ? (a.isFolder ? -1 : 1) : a.name.localeCompare(b.name)));
    for (const n of nodes) sortNodes(n.children);
}

/**
 * Nest a flat file list by path. Folders come first, then files, each by name;
 * a folder that only exists through its children's paths is created on the way.
 */
export function buildTree(files: EditorFile[]): TreeNode[] {
    const root: TreeNode = { name: "", path: "", file: null, isFolder: true, children: [] };
    const folders = new Map<string, TreeNode>([["", root]]);
    const folderFor = (path: string): TreeNode => {
        const known = folders.get(path);
        if (known) return known;
        const node: TreeNode = { name: baseName(path), path, file: null, isFolder: true, children: [] };
        folders.set(path, node);
        folderFor(dirName(path)).children.push(node);
        return node;
    };
    for (const f of [...files].sort((a, b) => a.path.localeCompare(b.path))) {
        if (f.kind === "folder") folderFor(f.path).file = f;
        else folderFor(dirName(f.path)).children.push({ name: baseName(f.path), path: f.path, file: f, isFolder: false, children: [] });
    }
    sortNodes(root.children);
    return root.children;
}

/** Every node of a tree by its path. */
export function treeIndex(nodes: TreeNode[], into = new Map<string, TreeNode>()): Map<string, TreeNode> {
    for (const n of nodes) {
        into.set(n.path, n);
        treeIndex(n.children, into);
    }
    return into;
}

/** The new path of a file dropped onto folder `targetDir` ("" = root), or null if nothing moves. */
export function movedPath(path: string, targetDir: string): string | null {
    if (dirName(path) === targetDir || isInside(targetDir, path)) return null;
    return joinPath(targetDir, baseName(path));
}

/** Segments the server refuses (`projects/paths.py`, FORBIDDEN_SEGMENTS). */
const FORBIDDEN_SEGMENTS = new Set([".", "..", ".git"]);
// eslint-disable-next-line no-control-regex
const CONTROL = /[\x00-\x1f\x7f]/;

/**
 * A path is valid when the server would take it (`normalise` in `projects/paths.py`): no
 * backslash or control character, at most 512 characters, and no segment that is empty, ".",
 * "..", ".git", longer than 255 or starting with "-". Checked here too so a bad name is refused
 * while it is typed; the server stays the one that decides.
 */
export function isValidPath(path: string): boolean {
    if (!path || path.length > 512 || path.includes("\\") || CONTROL.test(path)) return false;
    return path.split("/").every((s) => s !== "" && s.length <= 255 && !FORBIDDEN_SEGMENTS.has(s) && !s.startsWith("-"));
}

/**
 * Whether a typed name can stand in the tree: a valid path once trimmed, and a single segment
 * unless `nested` (a new file may be typed as "sections/intro.tex"; a rename gives ONE name,
 * moving is a drag).
 */
export function isValidName(name: string, nested = false): boolean {
    const trimmed = name.trim();
    return isValidPath(trimmed) && (nested || !trimmed.includes("/"));
}

/** The folders a path lies in, outermost first: "a/b/c.tex" → ["a", "a/b"]. */
export function ancestorDirs(path: string): string[] {
    const parts = path.split("/").slice(0, -1);
    return parts.map((_, i) => parts.slice(0, i + 1).join("/"));
}

/**
 * The file a (possibly absolute or "./"-prefixed) path from a log or synctex names:
 * the exact project path, else the longest project path it ends with.
 */
export function findByPath<T extends Pick<EditorFile, "path" | "kind">>(files: T[], path: string): T | null {
    const want = path.replace(/\\/g, "/").replace(/\/\.\//g, "/").replace(/^\.\//, "");
    const candidates = files.filter((f) => f.kind !== "folder" && (f.path === want || want.endsWith(`/${f.path}`)));
    return candidates.sort((a, b) => b.path.length - a.path.length)[0] ?? null;
}
