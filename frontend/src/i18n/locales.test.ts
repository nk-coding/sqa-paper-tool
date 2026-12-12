import { describe, expect, it } from "vitest";
import { messages, NAMESPACES as ALL } from "./index";


const NAMESPACES = ALL;

type Tree = { [key: string]: unknown };

/** Every leaf as `path → message`. */
function leaves(tree: Tree, prefix = ""): Map<string, string> {
    const out = new Map<string, string>();
    for (const [k, v] of Object.entries(tree)) {
        const path = prefix ? `${prefix}.${k}` : k;
        if (v && typeof v === "object") for (const [p, m] of leaves(v as Tree, path)) out.set(p, m);
        else out.set(path, String(v));
    }
    return out;
}

/** `{name}` placeholders of a message, sorted. */
const params = (msg: string) => [...msg.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
/** Number of plural branches (`a | b | c`). */
const branches = (msg: string) => msg.split(/\s\|\s/).length;

describe.each(NAMESPACES)("i18n %s: de ↔ en", (ns) => {
    const de = leaves(messages.de[ns] as Tree);
    const en = leaves(messages.en[ns] as Tree);

    it("has the same keys in both languages", () => {
        expect([...de.keys()].filter((k) => !en.has(k))).toEqual([]);
        expect([...en.keys()].filter((k) => !de.has(k))).toEqual([]);
    });

    it("has no empty messages", () => {
        const empty = [...de, ...en].filter(([, m]) => !m.trim()).map(([k]) => k);
        expect(empty).toEqual([]);
    });

    it("uses the same placeholders and plural forms", () => {
        const diff: string[] = [];
        for (const [k, m] of de) {
            const other = en.get(k);
            if (other === undefined) continue;
            if (params(m).join() !== params(other).join()) diff.push(`${k}: {${params(m)}} vs {${params(other)}}`);
            if (branches(m) !== branches(other)) diff.push(`${k}: ${branches(m)} vs ${branches(other)} plural forms`);
        }
        expect(diff).toEqual([]);
    });
});
