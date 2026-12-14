import { describe, expect, it } from "vitest";
import { flushPromises } from "@vue/test-utils";
import { effectScope } from "vue";
import type { SourcesApi } from "@/lib/sources/api";
import { parsePointer, pointerAncestors, pointerKey, pointerSelector } from "@/lib/sources/viewSelectors";
import { flattenTree, useJsonTree } from "./jsonTree";
import { logLines } from "./logText";

/**
 * The JSON tree (docs/guide/sources.md#data): a node's children are fetched only when it opens, in
 * windows; a cited pointer (`key:/runs/250/f1`) opens the way to it, fetching further windows of a long
 * array until the node is listed. Logs count their lines as the server does.
 */
const DOC = { runs: Array.from({ length: 300 }, (_, i) => ({ id: i, f1: i / 300 })), name: "eval" };

function lookup(pointer: string): unknown {
    return pointer.split("/").slice(1).reduce<unknown>((node, k) => (node as Record<string, unknown>)[k.replace(/~1/g, "/").replace(/~0/g, "~")], DOC);
}

function fakeApi(calls: string[]): SourcesApi {
    return {
        content: async (_k: string, _v: string, selector: string | null, page: { offset?: number; limit?: number } = {}) => {
            const pointer = parsePointer(selector) ?? "";
            const offset = page.offset ?? 0;
            const limit = page.limit ?? 200;
            calls.push(`${pointer}@${offset}+${limit}`);
            const node = lookup(pointer) as Record<string, unknown> | unknown[];
            const entries = Array.isArray(node) ? node.map((v, i) => [i, v] as const) : Object.entries(node);
            const children = entries.slice(offset, offset + limit).map(([k, v]) => ({
                key: k, pointer: `${pointer}/${k}`, type: Array.isArray(v) ? "array" : typeof v === "object" ? "object" : "number",
                size: typeof v === "object" && v ? Object.keys(v).length : null, preview: typeof v === "object" ? null : JSON.stringify(v),
            }));
            return { text: JSON.stringify(node), data: { type: "json", path: pointer, value_type: Array.isArray(node) ? "array" : "object", text_truncated: false, children, children_total: entries.length, offset, limit, more: offset + children.length < entries.length } };
        },
    } as unknown as SourcesApi;
}

describe("JSON pointers", () => {
    it("are selectors, with their ancestors and unescaped keys", () => {
        expect(pointerSelector("/runs/0")).toBe("key:/runs/0");
        expect(pointerSelector("")).toBe("");
        expect(parsePointer("key:/a~1b")).toBe("/a~1b");
        expect(parsePointer("")).toBe("");
        expect(parsePointer("row:1")).toBeNull();
        expect(pointerAncestors("/runs/250/f1")).toEqual(["", "/runs", "/runs/250"]);
        expect(pointerKey("/a~1b~0c")).toBe("a/b~c");
    });
});

describe("the JSON tree", () => {
    it("loads the root, opens nodes lazily and lists a cited node deep in a long array", async () => {
        const calls: string[] = [];
        const scope = effectScope();
        const tree = scope.run(() => useJsonTree(() => ({ api: fakeApi(calls), key: "eval", version: "abc" })))!;
        await flushPromises();
        expect(calls).toEqual(["@0+200"]);
        expect(tree.rows.value.map((r) => (r.kind === "node" ? r.child.key : "more"))).toEqual(["runs", "name"]);
        await tree.expandTo("/runs/250/f1");
        await flushPromises();
        expect(calls).toEqual(["@0+200", "/runs@0+200", "/runs@200+1000", "/runs/250@0+200"]);
        const rows = flattenTree(tree.nodes.value, tree.open.value);
        const cited = rows.find((r) => r.kind === "node" && r.child.pointer === "/runs/250/f1");
        expect(cited && cited.depth).toBe(2);
        scope.stop();
    });
});

describe("log lines", () => {
    it("are counted as the server counts them", () => {
        expect(logLines("﻿a  \r\nb\rc\n\n")).toEqual(["a", "b", "c", ""]);
        expect(logLines("one\ntwo\n")).toEqual(["one", "two"]);
    });
});
