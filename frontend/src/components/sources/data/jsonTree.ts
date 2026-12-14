/**
 * A JSON version as a lazily expanding tree: a node's children come in windows of {@link CHILDREN}
 * from the content route (`selector=key:<pointer>&offset=&limit=`), on expanding it or asking for more.
 * `expandTo` opens the way to a cited pointer, loading further windows until the node is listed.
 */
import { computed, ref, shallowRef, triggerRef, watch } from "vue";
import { errorText } from "@/lib/api";
import type { SourcesApi } from "@/lib/sources/api";
import { pointerAncestors, pointerSelector } from "@/lib/sources/viewSelectors";
import type { JsonChild, JsonWindow } from "@/lib/sources/viewTypes";

export const CHILDREN = 200;
const MAX_WINDOWS = 25;

export interface JsonNode {
    children: JsonChild[];
    total: number;
    more: boolean;
    loading: boolean;
    error: string | null;
}

export type JsonRow =
    | { kind: "node"; child: JsonChild; depth: number; open: boolean }
    | { kind: "more"; parent: string; depth: number; left: number };

/** The visible rows: every open node's loaded children, depth first, and a *more* row where more wait. */
export function flattenTree(nodes: ReadonlyMap<string, JsonNode>, open: ReadonlySet<string>, pointer = "", depth = 0, out: JsonRow[] = []): JsonRow[] {
    const node = nodes.get(pointer);
    if (!node) return out;
    for (const child of node.children) {
        const isOpen = open.has(child.pointer) && !!child.size;
        out.push({ kind: "node", child, depth, open: isOpen });
        if (isOpen) flattenTree(nodes, open, child.pointer, depth + 1, out);
    }
    if (node.more) out.push({ kind: "more", parent: pointer, depth, left: node.total - node.children.length });
    return out;
}

export function useJsonTree(args: () => { api: SourcesApi; key: string; version: string }) {
    const nodes = shallowRef(new Map<string, JsonNode>());
    const open = ref(new Set<string>());
    const root = shallowRef<JsonWindow | null>(null);
    const error = ref<string | null>(null);
    let generation = 0;

    function put(pointer: string, node: JsonNode) {
        nodes.value.set(pointer, node);
        triggerRef(nodes);
    }

    let inflight = new Map<string, Promise<JsonNode | null>>();

    /** Load the next window of a node's children (the first when none is loaded; one load at a time). */
    function load(pointer: string, limit = CHILDREN): Promise<JsonNode | null> {
        const running = inflight.get(pointer);
        if (running) return running;
        const loads = inflight;
        const p = fetchWindow(pointer, limit).finally(() => loads.delete(pointer));
        inflight.set(pointer, p);
        return p;
    }

    async function fetchWindow(pointer: string, limit: number): Promise<JsonNode | null> {
        const gen = generation;
        const had = nodes.value.get(pointer);
        const offset = had?.children.length ?? 0;
        put(pointer, { children: had?.children ?? [], total: had?.total ?? 0, more: had?.more ?? false, loading: true, error: null });
        try {
            const a = args();
            const content = await a.api.content(a.key, a.version, pointerSelector(pointer) || null, { offset, limit });
            const data = content.data as JsonWindow | undefined;
            if (gen !== generation) return null;
            if (!data || data.type !== "json") throw new Error("not JSON");
            if (!pointer) root.value = data;
            const node = { children: [...(had?.children ?? []), ...data.children], total: data.children_total, more: data.more, loading: false, error: null };
            put(pointer, node);
            return node;
        } catch (err) {
            if (gen !== generation) return null;
            put(pointer, { children: had?.children ?? [], total: had?.total ?? 0, more: had?.more ?? false, loading: false, error: errorText(err) });
            if (!pointer) error.value = errorText(err);
            return null;
        }
    }

    function toggle(pointer: string, want?: boolean): void {
        const next = new Set(open.value);
        const on = want ?? !next.has(pointer);
        if (on) next.add(pointer);
        else next.delete(pointer);
        open.value = next;
        if (on && !nodes.value.has(pointer)) void load(pointer);
    }

    /** Open every ancestor of `pointer` and load windows until each step down is listed. */
    async function expandTo(pointer: string): Promise<void> {
        const path = [...pointerAncestors(pointer), pointer];
        for (let i = 0; i < path.length - 1; i++) {
            const parent = path[i];
            if (parent) toggle(parent, true);
            let node: JsonNode | null | undefined = nodes.value.get(parent);
            for (let n = 0; n < MAX_WINDOWS && !node?.children.some((c) => c.pointer === path[i + 1]); n++) {
                if (node?.error || (node && !node.more && !node.loading)) return;
                node = await load(parent, n ? 1000 : CHILDREN);
                if (!node) return;
            }
        }
    }

    watch(args, () => {
        generation++;
        inflight = new Map();
        nodes.value = new Map();
        open.value = new Set();
        root.value = null;
        error.value = null;
        void load("");
    }, { immediate: true, deep: true });

    const rows = computed(() => flattenTree(nodes.value, open.value));
    return { nodes, open, root, error, rows, load, toggle, expandTo };
}
