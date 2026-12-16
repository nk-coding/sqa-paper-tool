/**
 * What a comment or claim was first written about (docs/develop/anchors.md, "What an anchor was first
 * placed on"): the anchor's `original_quote` never changes, its `quote` follows the text.
 */
import type { Anchor } from "./types";

const squash = (s: string) => s.replace(/\s+/g, " ").trim();

/** How the passage differs from what the annotation was first written about. `null`: unchanged (or
 * unknown). `moved`: same words in another file; `changed`: other words; `gone`: the passage is orphaned. */
export function originChange(anchor: Anchor): "changed" | "moved" | "gone" | null {
    const original = anchor.original_quote;
    if (original == null) return null;
    if (anchor.state === "orphaned") return "gone";
    if (squash(original) !== squash(anchor.quote)) return "changed";
    if (anchor.original_path && anchor.path && anchor.original_path !== anchor.path) return "moved";
    return null;
}

/** An origin as one text for a read-only editor: the text, the passage's character offsets and the
 * (1-based) lines it covers. */
export function originView(o: { first_line: number; before: string; passage: string; after: string }) {
    const start = o.before.length;
    const end = start + o.passage.length;
    const first = o.first_line + (o.before.match(/\n/g)?.length ?? 0);
    return { text: o.before + o.passage + o.after, mark: { start, end }, lines: { start: first, end: first + (o.passage.match(/\n/g)?.length ?? 0) } };
}
