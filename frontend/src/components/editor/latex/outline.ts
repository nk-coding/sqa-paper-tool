/**
 * Project outline across files (pure): one root document in source order, \input/\include/\subfile
 * expanded in place. The root is the one the open file belongs to (see {@link outlineRoot}); files the
 * root never reaches are not listed.
 */
import type { LatexStructure } from "./structure";

export interface OutlineSource {
    fileId: string;
    path: string;
    structure: LatexStructure;
}

export interface OutlineItem {
    id: string;
    kind: "section" | "figure" | "table";
    /** Sectioning level (part 0 … subparagraph 6); floats take their section's level + 1. */
    level: number;
    /** Nesting depth in the displayed tree (0 = top). */
    depth: number;
    title: string;
    starred: boolean;
    label: string | null;
    fileId: string;
    path: string;
    line: number;
    from: number;
}

function dirname(path: string): string {
    const i = path.lastIndexOf("/");
    return i < 0 ? "" : path.slice(0, i + 1);
}

function normalise(path: string): string {
    const parts: string[] = [];
    for (const seg of path.replace(/^\.\//, "").split("/")) {
        if (seg === "..") parts.pop();
        else if (seg && seg !== ".") parts.push(seg);
    }
    return parts.join("/");
}

/** Resolve an \input/\include target against the project root, then the including file's folder. */
export function resolveTexPath(target: string, fromPath: string, known: (path: string) => boolean): string | null {
    const t = target.trim();
    if (!t) return null;
    for (const base of ["", dirname(fromPath)]) {
        for (const candidate of [t, `${t}.tex`]) {
            const p = normalise(base + candidate);
            if (known(p)) return p;
        }
    }
    return null;
}

type Event = { from: number; run: () => void };

/** Flatten the outline of the document rooted at `rootPath` (nothing when it is null or unknown). */
export function flattenOutline(sources: OutlineSource[], rootPath: string | null): OutlineItem[] {
    const byPath = new Map(sources.map((s) => [s.path, s]));
    const items: OutlineItem[] = [];
    const visited = new Set<string>();
    const walk = (path: string) => {
        const src = byPath.get(path);
        if (!src || visited.has(path)) return;
        visited.add(path);
        const events: Event[] = [
            ...src.structure.sections.map((s) => ({ from: s.from, run: () => items.push(sectionItem(src, s)) })),
            ...src.structure.floats.map((f) => ({ from: f.from, run: () => items.push(floatItem(src, f)) })),
            ...src.structure.includes.map((inc) => ({
                from: inc.from,
                run: () => {
                    const target = resolveTexPath(inc.path, path, (p) => byPath.has(p));
                    if (target) walk(target);
                },
            })),
        ];
        events.sort((a, b) => a.from - b.from).forEach((e) => e.run());
    };
    if (rootPath) walk(rootPath);
    return assignDepth(items);
}

/** Paths a root document reaches through \input/\include/\subfile (the root included). */
function reachable(byPath: Map<string, OutlineSource>, root: string): Set<string> {
    const seen = new Set<string>();
    const stack = [root];
    while (stack.length) {
        const path = stack.pop()!;
        const src = byPath.get(path);
        if (!src || seen.has(path)) continue;
        seen.add(path);
        for (const inc of src.structure.includes) {
            const target = resolveTexPath(inc.path, path, (p) => byPath.has(p));
            if (target) stack.push(target);
        }
    }
    return seen;
}

/** Root documents: the main file first, then every other file with \documentclass in path order. */
export function outlineRoots(sources: OutlineSource[], mainPath: string | null): string[] {
    const known = new Set(sources.map((s) => s.path));
    const others = sources.filter((s) => s.structure.documentClass && s.path !== mainPath).map((s) => s.path).sort();
    return mainPath && known.has(mainPath) ? [mainPath, ...others] : others;
}

/**
 * The root whose outline to show while `openPath` is open: the first root (main file first) that
 * reaches it; an orphan (reached from no root) is its own root; no open .tex file → the main file.
 */
export function outlineRoot(sources: OutlineSource[], mainPath: string | null, openPath: string | null): string | null {
    const byPath = new Map(sources.map((s) => [s.path, s]));
    if (!openPath || !byPath.has(openPath)) return mainPath;
    return outlineRoots(sources, mainPath).find((root) => reachable(byPath, root).has(openPath)) ?? openPath;
}

/**
 * The root document *Compile* builds while `openPath` is open: the file itself when it is a root (the main
 * file or a `\documentclass`), else a root that inputs it, `shown` (the document on screen) before the
 * main file before the others. Null when no document contains the file: there is nothing to compile it with.
 */
export function compileRoot(sources: OutlineSource[], mainPath: string | null, openPath: string | null, shown: string | null): string | null {
    const byPath = new Map(sources.map((s) => [s.path, s]));
    if (!openPath || !byPath.has(openPath)) return null;
    const roots = outlineRoots(sources, mainPath).filter((path) => path.endsWith(".tex"));
    if (roots.includes(openPath)) return openPath;
    const reaches = (root: string) => reachable(byPath, root).has(openPath);
    if (shown && roots.includes(shown) && reaches(shown)) return shown;
    return roots.find(reaches) ?? null;
}

function sectionItem(src: OutlineSource, s: LatexStructure["sections"][number]): OutlineItem {
    return {
        id: `${src.fileId}:${s.from}`, kind: "section", level: s.level, depth: 0, title: s.title, starred: s.starred,
        label: null, fileId: src.fileId, path: src.path, line: s.line, from: s.from,
    };
}

function floatItem(src: OutlineSource, f: LatexStructure["floats"][number]): OutlineItem {
    return {
        id: `${src.fileId}:${f.from}`, kind: f.env.startsWith("table") || f.env === "wraptable" ? "table" : "figure",
        level: 99, depth: 0, title: f.caption ?? "", starred: false, label: f.label, fileId: src.fileId, path: src.path,
        line: f.line, from: f.from,
    };
}

function assignDepth(items: OutlineItem[]): OutlineItem[] {
    const stack: number[] = [];
    for (const item of items) {
        if (item.kind === "section") {
            while (stack.length && stack[stack.length - 1] >= item.level) stack.pop();
            item.depth = stack.length;
            stack.push(item.level);
        } else {
            item.depth = stack.length;
            item.level = (stack[stack.length - 1] ?? -1) + 1;
        }
    }
    return items;
}

/** Index of the outline item the cursor is in: the last item of that file at or before `pos`. */
export function currentOutlineIndex(items: OutlineItem[], fileId: string, pos: number): number {
    let best = -1;
    let firstOfFile = -1;
    items.forEach((item, i) => {
        if (item.fileId !== fileId) return;
        if (firstOfFile < 0) firstOfFile = i;
        if (item.from <= pos && (best < 0 || item.from >= items[best].from)) best = i;
    });
    // Before the first heading of an included file: the item that precedes the file in reading order.
    if (best < 0 && firstOfFile > 0) best = firstOfFile - 1;
    return best;
}
