/**
 * The file tree's keyboard (ported from mpa-corpus `ProjectFileTree`): arrows walk the rows as
 * drawn, Right/Left open, close and go in or out, Home/End jump, Enter and Space open a file or
 * toggle a folder, F2 renames, Delete asks to delete, and typing letters jumps to the next row
 * starting with them.
 */
import type { Ref } from "vue";
import type { TreeNode } from "@/lib/writing/tree";
import { arrowLeft, arrowRight, stepTo, typeAheadTarget, type ArrowMove, type FileTreeContext, type TreeRow } from "./treeContext";

export interface TreeKeyDeps {
    tree: FileTreeContext;
    rows: Ref<TreeRow[]>;
    order: Ref<string[]>;
    byPath: Ref<Map<string, TreeNode>>;
    currentPath(): string | null;
    focusRow(path: string | null): void;
}

/** What a key does to the tree; true when it acted (the key is then consumed). */
type TreeKey = (node: TreeNode | null) => boolean;

/** How long a typed prefix stands before the next keystroke starts a new one. */
const TYPE_GAP = 900;

export function useTreeKeys(d: TreeKeyDeps) {
    const { tree } = d;

    function apply(move: ArrowMove): boolean {
        if (!move) return false;
        const node = d.byPath.value.get(move.path);
        if (move.kind === "focus") d.focusRow(move.path);
        else if (node) tree.setOpen(node, move.kind === "open");
        return true;
    }

    const step = (delta: number): TreeKey => () => (d.focusRow(stepTo(d.order.value, d.currentPath(), delta)), true);
    const edge = (last: boolean): TreeKey => () => (d.focusRow(d.order.value[last ? d.order.value.length - 1 : 0] ?? null), true);
    const press: TreeKey = (node) => !!node && (tree.press(node), true);
    const act = (action: "rename" | "delete"): TreeKey => (node) => !!node && tree.mutable(node) && (tree.act(action, node), true);

    const keys = new Map<string, TreeKey>([
        ["ArrowDown", step(1)],
        ["ArrowUp", step(-1)],
        ["Home", edge(false)],
        ["End", edge(true)],
        ["ArrowRight", (node) => !!node && apply(arrowRight(node, tree.isOpen(node)))],
        ["ArrowLeft", (node) => !!node && apply(arrowLeft(node, tree.isOpen(node)))],
        ["Enter", press],
        [" ", press],
        ["F2", act("rename")],
        ["Delete", act("delete")],
    ]);

    let typed = "";
    let typedAt = 0;

    /** One printable character and no modifier: everything else is a command, and a browser
     *  shortcut a tree swallows is a browser somebody believes is broken. */
    function typeAhead(event: KeyboardEvent): boolean {
        if (event.key.length !== 1 || event.ctrlKey || event.metaKey || event.altKey) return false;
        const now = Date.now();
        typed = now - typedAt > TYPE_GAP ? event.key : typed + event.key;
        typedAt = now;
        const target = typeAheadTarget(d.rows.value, d.currentPath(), typed);
        if (target !== null) d.focusRow(target);
        return target !== null;
    }

    function onKeydown(event: KeyboardEvent): void {
        // While a name is typed every key is an ordinary key (the field stops them itself too).
        if (tree.renamingPath.value !== null || tree.creating.value !== null) return;
        const path = d.currentPath();
        const node = path === null ? null : d.byPath.value.get(path) ?? null;
        const handle = keys.get(event.key);
        const acted = handle ? handle(node) : typeAhead(event);
        if (acted) event.preventDefault();
    }

    return { onKeydown };
}
