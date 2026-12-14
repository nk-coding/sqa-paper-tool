/**
 * Collapsing the outline (pure): which rows show under collapsed sections, ←/→ on a row (as in the
 * file tree, `tree/treeContext.ts`), collapse/expand all, revealing the row under the cursor, and the
 * collapsed set kept in localStorage per project and root document.
 *
 * Rows are remembered by a key that survives typing (path, kind, title and the how-manieth such row),
 * not by the item id, which holds a source offset.
 */
import { STORAGE_KEYS } from "@/lib/storageKeys";

import type { OutlineItem } from "./outline";

/** One stable key per item, in the order of `items`. */
export function foldKeys(items: OutlineItem[]): string[] {
    const seen = new Map<string, number>();
    return items.map((item) => {
        const base = `${item.path}\u0000${item.kind}\u0000${item.title}`;
        const n = (seen.get(base) ?? 0) + 1;
        seen.set(base, n);
        return `${base}\u0000${n}`;
    });
}

export const hasChildren = (items: OutlineItem[], i: number) => (items[i + 1]?.depth ?? -1) > items[i].depth;

/** The row a row sits under (-1 at the top). */
export function parentIndex(items: OutlineItem[], i: number): number {
    for (let j = i - 1; j >= 0; j--) if (items[j].depth < items[i].depth) return j;
    return -1;
}

export interface OutlineRow { item: OutlineItem; index: number; key: string; parent: boolean }

/** Rows not hidden under a collapsed section, with their index in `items`. */
export function visibleRows(items: OutlineItem[], keys: string[], collapsed: ReadonlySet<string>): OutlineRow[] {
    const out: OutlineRow[] = [];
    let hideDeeperThan = Infinity;
    items.forEach((item, index) => {
        if (item.depth <= hideDeeperThan) hideDeeperThan = Infinity;
        if (item.depth > hideDeeperThan) return;
        const parent = hasChildren(items, index);
        out.push({ item, index, key: keys[index], parent });
        if (parent && collapsed.has(keys[index])) hideDeeperThan = item.depth;
    });
    return out;
}

/** Every row with children collapsed. */
export function collapseAll(items: OutlineItem[], keys: string[]): Set<string> {
    return new Set(keys.filter((_, i) => hasChildren(items, i)));
}

/** `collapsed` without the ancestors of row `i`, so it shows; the same set when nothing hid it. */
export function reveal(items: OutlineItem[], keys: string[], collapsed: ReadonlySet<string>, i: number): ReadonlySet<string> {
    const hiding: string[] = [];
    for (let p = parentIndex(items, i); p >= 0; p = parentIndex(items, p)) if (collapsed.has(keys[p])) hiding.push(keys[p]);
    if (!hiding.length) return collapsed;
    const next = new Set(collapsed);
    hiding.forEach((k) => next.delete(k));
    return next;
}

export type OutlineMove = { kind: "expand" | "collapse"; key: string } | { kind: "focus"; index: number } | null;

/** →: expand a collapsed row; on an expanded one go to its first child. ←: collapse an expanded row, else go to its parent. */
export function outlineArrow(key: string, items: OutlineItem[], keys: string[], collapsed: ReadonlySet<string>, i: number): OutlineMove {
    const parent = hasChildren(items, i);
    const open = parent && !collapsed.has(keys[i]);
    if (key === "ArrowRight") {
        if (!parent) return null;
        return open ? { kind: "focus", index: i + 1 } : { kind: "expand", key: keys[i] };
    }
    if (key !== "ArrowLeft") return null;
    if (open) return { kind: "collapse", key: keys[i] };
    const up = parentIndex(items, i);
    return up >= 0 ? { kind: "focus", index: up } : null;
}

// ---------------------------------------------------------------------------- storage

const storageName = (projectId: string) => STORAGE_KEYS.outlineFolds + projectId;

function storage(): Storage | null {
    try {
        return typeof localStorage === "undefined" ? null : localStorage;
    } catch {
        return null;
    }
}

function readAll(projectId: string): Record<string, string[]> {
    try {
        const parsed: unknown = JSON.parse(storage()?.getItem(storageName(projectId)) ?? "{}");
        return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? (parsed as Record<string, string[]>) : {};
    } catch {
        return {};
    }
}

/** The collapsed rows of one root document's outline in this browser. */
export function loadFolds(projectId: string, rootPath: string): Set<string> {
    const keys = readAll(projectId)[rootPath];
    return new Set(Array.isArray(keys) ? keys.filter((k) => typeof k === "string") : []);
}

export function saveFolds(projectId: string, rootPath: string, collapsed: ReadonlySet<string>): void {
    const all = readAll(projectId);
    if (collapsed.size) all[rootPath] = [...collapsed];
    else delete all[rootPath];
    const s = storage();
    if (!s) return;
    if (Object.keys(all).length) s.setItem(storageName(projectId), JSON.stringify(all));
    else s.removeItem(storageName(projectId));
}
