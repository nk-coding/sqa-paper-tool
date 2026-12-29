/**
 * What a row of the file tree needs to know about the tree it is in, and the pure parts of the
 * tree (the rows as drawn, where the arrows go, where a drop lands, the geometry).
 *
 * Ported from mpa-corpus (`components/projects/treeContext.ts`, `lib/tree.ts`): the tree is ONE
 * widget, not recursive self-contained rows. Which row the arrows move to depends on which rows
 * are on screen, and the row above a child is its parent's last descendant, three components
 * away; so the tree is flattened as it is drawn ({@link visibleRows}) and every question about
 * neighbours is asked of that list. The rows read the tree's state by injection
 * ({@link fileTreeKey}) instead of props relayed through every level.
 */
import type { InjectionKey, Ref } from "vue";
import { dirName, isInside, movedPath, type TreeNode } from "@/lib/writing/tree";

// --- geometry ------------------------------------------------------------------------------
// One column at the left of every row (the chevron of a folder, the icon of a file), one
// icon's width per level, and a guide down the middle of every open folder's chevron.

/** One level of nesting: the width of an icon (`size-3.5`). */
export const TREE_STEP = 14;
/** From a row's icon column to the guide of the level it hangs under: half an icon. */
export const TREE_GUIDE = 7;
/** Where the first level's icon column starts inside the list (with its `p-1.5`, 12 px from the
 *  panel's edge, the inset of the panel header's title). */
export const TREE_ROOT = 6;

/** Where a row's icon column starts. */
export function treeIndent(depth: number): number {
    return TREE_ROOT + depth * TREE_STEP;
}

/** Where the guide of nesting level `level` (1 = the children of a top-level folder) is drawn. */
export function guideLeft(level: number): number {
    return treeIndent(level - 1) + TREE_GUIDE;
}

// --- the rows as drawn ---------------------------------------------------------------------

/**
 * What is being named in place inside `dir` ("" = the project root): a new file, folder or diagram
 * (the diagram format's id, `lib/diagrams/formats.ts`).
 */
export interface Creating {
    dir: string;
    type: "text" | "folder" | "hylimo" | "drawio";
}

/** One line of the tree as drawn: a node at its depth, or the row a new entry is named in. */
export type TreeRow =
    | { kind: "node"; key: string; node: TreeNode; depth: number }
    | { kind: "new"; key: "new"; depth: number; type: Creating["type"]; taken: string[] };

/**
 * The tree flattened to the rows on screen, top to bottom. The children of a folder in
 * `collapsed` are left out. The row of a new entry is the LAST of its group (it has no place
 * among its siblings to defend yet), and an empty folder still shows it.
 */
export function visibleRows(nodes: TreeNode[], collapsed: ReadonlySet<string>, creating?: Creating | null): TreeRow[] {
    const out: TreeRow[] = [];
    const naming = (group: TreeNode[], dir: string, depth: number) => {
        if (creating?.dir !== dir) return;
        out.push({ kind: "new", key: "new", depth, type: creating.type, taken: group.map((n) => n.name) });
    };
    const visit = (group: TreeNode[], depth: number) => {
        for (const node of group) {
            out.push({ kind: "node", key: node.path, node, depth });
            if (!node.isFolder || collapsed.has(node.path)) continue;
            visit(node.children, depth + 1);
            naming(node.children, node.path, depth + 1);
        }
    };
    visit(nodes, 0);
    naming(nodes, "", 0);
    return out;
}

/** The node rows' paths, top to bottom: what "the row below this one" means. */
export function rowOrder(rows: TreeRow[]): string[] {
    return rows.flatMap((r) => (r.kind === "node" ? [r.node.path] : []));
}

// --- the keyboard --------------------------------------------------------------------------

/** The row `delta` rows from `current`, clamped (not wrapped: the end of a list is its end).
 *  Without a current row, the first one. */
export function stepTo(order: string[], current: string | null, delta: number): string | null {
    if (!order.length) return null;
    const at = current === null ? -1 : order.indexOf(current);
    if (at < 0) return order[0];
    return order[Math.min(order.length - 1, Math.max(0, at + delta))];
}

/** What a horizontal arrow does to a row. */
export type ArrowMove = { kind: "open" | "close"; path: string } | { kind: "focus"; path: string } | null;

/** Right: open a closed folder; on an open one with children, go into it. */
export function arrowRight(node: TreeNode, open: boolean): ArrowMove {
    if (!node.isFolder) return null;
    if (!open) return { kind: "open", path: node.path };
    return node.children.length ? { kind: "focus", path: node.children[0].path } : null;
}

/** Left: close an open folder; from anything else go out to the folder it is in. */
export function arrowLeft(node: TreeNode, open: boolean): ArrowMove {
    if (node.isFolder && open) return { kind: "close", path: node.path };
    const parent = dirName(node.path);
    return parent ? { kind: "focus", path: parent } : null;
}

/**
 * Type-ahead: the next row whose name starts with `typed`. A single letter walks on from the
 * row after `current` through the rows that start with it; a longer prefix stays put and
 * narrows, so "s", "se", "sec" is one search rather than three jumps.
 */
export function typeAheadTarget(rows: TreeRow[], current: string | null, typed: string): string | null {
    const nodes = rows.flatMap((r) => (r.kind === "node" ? [r.node] : []));
    if (!nodes.length || !typed) return null;
    const here = current === null ? -1 : nodes.findIndex((n) => n.path === current);
    const from = typed.length > 1 ? Math.max(here, 0) : here + 1;
    const prefix = typed.toLowerCase();
    for (let i = 0; i < nodes.length; i++) {
        const node = nodes[(from + i) % nodes.length];
        if (node.name.toLowerCase().startsWith(prefix)) return node.path;
    }
    return null;
}

// --- dragging ------------------------------------------------------------------------------

/** The folder a drop on this row lands in: a folder takes it, a file hands it to its folder
 *  (the tree is sorted by name, so there is no "above" or "below" a file to drop at). */
export function dropDirOf(node: TreeNode): string {
    return node.isFolder ? node.path : dirName(node.path);
}

/** Whether `dragged` may move into `dir`: not where it already is, not into itself. */
export function canMoveInto(dragged: TreeNode | null, dir: string): boolean {
    return !!dragged?.file && !dragged.file.generated && movedPath(dragged.path, dir) !== null;
}

/** Whether a row is drawn as part of the drop target: everything inside the target folder
 *  lights up, so it is clear which folder (and not which row) takes the drop. */
export function inDropTarget(path: string, dropDir: string | null): boolean {
    return !!dropDir && isInside(path, dropDir);
}

// --- what a row sees -----------------------------------------------------------------------

/** What a row (or the empty area, `node` null = the project root) can ask the tree for. */
export type NodeAction = "newFile" | "newHylimo" | "newDrawio" | "newFolder" | "upload" | "moveBib" | "rename" | "delete";

export interface FileTreeContext {
    /** Path of the file in the active editor tab: the row that is highlighted. */
    activePath: Readonly<Ref<string | null>>;
    canEdit: Readonly<Ref<boolean>>;
    /** The project's main file (marked with a star). */
    mainPath: Readonly<Ref<string>>;
    /** The root document whose PDF is on screen (marked with an eye); null before the first PDF. */
    pdfPath: Readonly<Ref<string | null>>;
    /** The row that carries the tab stop. A tree is ONE stop, not one per file; the arrows are
     *  the way through it. */
    focusPath: Ref<string | null>;
    /** The row being renamed in place, if any. */
    renamingPath: Ref<string | null>;
    /** What is being named in place, or null. One ref, not a flag plus a folder: "creating,
     *  somewhere" is not a state this can be in. */
    creating: Ref<Creating | null>;
    /** The context menu that is open: a row's path, "" the empty area's (the root), null none. One
     *  ref, so a right-click on a row while the empty area's menu is open swaps the menus instead of
     *  stacking a second one (the open menu's trigger keeps taking pointer events, reka). */
    openMenu: Ref<string | null>;
    /** A menu's `update:open`: opening it closes any other; closing it leaves a newer one open. */
    setMenu(key: string, open: boolean): void;
    /** The row being dragged inside the tree; null during a desktop file drop (an upload). */
    dragging: Ref<TreeNode | null>;
    /** The folder a drag would land in ("" = the project root), or null. */
    dropDir: Ref<string | null>;
    isOpen(node: TreeNode): boolean;
    setOpen(node: TreeNode, open: boolean): void;
    /** Whether the row may be renamed, moved and deleted (editors; not generated files). */
    mutable(node: TreeNode): boolean;
    /** Whether the row is a .bib of the user's whose papers can move to Literature (editors, not guests). */
    movableBib(node: TreeNode): boolean;
    /** The names a row may not be renamed to: its siblings'. */
    taken(node: TreeNode): string[];
    /** A click, or Enter: a folder opens or closes, a file opens in the editor. */
    press(node: TreeNode): void;
    act(action: NodeAction, node: TreeNode | null): void;
    /** Done typing in a row: with a name, rename to it; without one, the rename was given up. */
    rename(node: TreeNode, name?: string): void;
    /** Done typing in the new row: with a name, create it; without one, it was given up. */
    create(name?: string): void;
    /** A drag over a row or the empty area wants to land in `dir`. */
    dragOver(event: DragEvent, dir: string): void;
    drop(event: DragEvent, dir: string): void;
}

export const fileTreeKey = Symbol("sqa.fileTree") as InjectionKey<FileTreeContext>;

/** Whether a drag carries files from outside the browser: an upload, a different gesture from
 *  dragging a row about inside the tree. */
export function carriesFiles(event: DragEvent): boolean {
    return Array.from(event.dataTransfer?.types ?? []).includes("Files");
}
