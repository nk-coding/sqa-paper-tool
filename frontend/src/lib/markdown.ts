/**
 * Markdown → safe HTML for the chat (`.agent-md`). Owner: chat.
 *
 * remark (+ GFM) → rehype → string, then DOMPurify before anything reaches
 * `v-html`: the text comes from an LLM. Raw HTML in the markdown is not passed
 * through at all (`allowDangerousHtml` off), images are dropped (nothing the
 * model writes may make the browser fetch a URL), and links open in a new tab.
 *
 * {@link renderAnswer} additionally turns `[Quelle n]` markers into
 * `<button class="citation" data-citation="n">` for every `n` the answer's
 * sources know; unknown numbers are removed (ARCHITECTURE.md §7).
 */
import DOMPurify from "dompurify";
import type { Element, ElementContent, Root, Text } from "hast";
import rehypeStringify from "rehype-stringify";
import { remark } from "remark";
import remarkGfm from "remark-gfm";
import remarkRehype from "remark-rehype";
import { visit } from "unist-util-visit";
import { citedNumbers, splitCitations } from "./citations";

export interface RenderOptions {
    /**
     * Keep the result for the next call with the same input (default on).
     * Off for text that is still streaming in: each prefix is seen once and
     * would only push the finished messages out of the cache.
     */
    memo?: boolean;
}

export interface RenderAnswerOptions extends RenderOptions {
    /** The pill's text for one source number (default `n`). */
    label?: (no: number) => string;
    /** The pill's accessible name / native title (default none). */
    title?: (no: number) => string | undefined;
}

/**
 * Rendered HTML by input, least recently used out first. A long chat renders
 * every message again when it is re-opened, the scratchpad on every
 * keystroke of an edit; remark + DOMPurify cost a few ms per message.
 */
const CACHE_MAX = 500;
const cache = new Map<string, string>();

function memoized(key: string, use: boolean, make: () => string): string {
    if (!use) return make();
    const hit = cache.get(key);
    if (hit !== undefined) {
        cache.delete(key);
        cache.set(key, hit);
        return hit;
    }
    const html = make();
    cache.set(key, html);
    if (cache.size > CACHE_MAX) cache.delete(cache.keys().next().value!);
    return html;
}

/** Entries in the render cache (tests). */
export function renderCacheSize(): number {
    return cache.size;
}

interface CitationConfig {
    valid: ReadonlySet<number>;
    opts: RenderAnswerOptions;
}

/** Rehype: drop `img` (keep alt text as words), harden links. */
function rehypeHarden() {
    return (tree: Root) => {
        visit(tree, "element", (node: Element, index, parent) => {
            if (!parent || index === undefined) return;
            if (node.tagName === "img") {
                const alt = typeof node.properties?.alt === "string" ? node.properties.alt : "";
                const repl: Text[] = alt.trim() ? [{ type: "text", value: alt }] : [];
                parent.children.splice(index, 1, ...repl);
                return index;
            }
            if (node.tagName === "a") {
                node.properties = { ...node.properties, target: "_blank", rel: ["noopener", "noreferrer"] };
            }
        });
    };
}

/** Rehype: citation brackets in text (not in code) → citation buttons. */
function rehypeCitations(citations?: CitationConfig) {
    return (tree: Root) => {
        if (!citations) return;
        const { valid, opts } = citations;
        visit(tree, "text", (node: Text, index, parent) => {
            if (!parent || index === undefined || parent.type !== "element") return;
            if (parent.tagName === "code" || parent.tagName === "pre") return;
            if (!node.value.includes("[")) return;
            const segments = splitCitations(node.value, valid);
            if (segments.length === 1 && "text" in segments[0] && segments[0].text === node.value) {
                return;
            }
            const out: ElementContent[] = [];
            for (const seg of segments) {
                if ("text" in seg) {
                    out.push({ type: "text", value: seg.text });
                    continue;
                }
                // Two numbers that render the same label (same page cited
                // twice in one bracket) show once.
                const labels = new Set<string>();
                for (const no of seg.cite) {
                    const label = opts.label ? opts.label(no) : String(no);
                    if (labels.has(label)) continue;
                    labels.add(label);
                    const title = opts.title?.(no);
                    out.push({
                        type: "element",
                        tagName: "button",
                        properties: {
                            type: "button",
                            className: ["citation"],
                            dataCitation: String(no),
                            // A target inside running text: touch keeps the line's height (index.css).
                            dataInlineTarget: "",
                            ...(title ? { ariaLabel: title } : {}),
                        },
                        children: [{ type: "text", value: label }],
                    });
                }
            }
            parent.children.splice(index, 1, ...out);
            return index + out.length;
        });
    };
}

const PURIFY_CONFIG = {
    FORBID_TAGS: ["img", "style", "script", "iframe", "form", "input", "textarea", "select", "svg", "math"],
    FORBID_ATTR: ["style", "srcset"],
    ADD_ATTR: ["target"],
};

/** DOMPurify, where there is a DOM to run it on (always, in the browser). */
export function sanitize(html: string): string {
    if (!DOMPurify.isSupported) return html.replace(/<[^>]*>/g, "");
    return DOMPurify.sanitize(html, PURIFY_CONFIG) as unknown as string;
}

function toHtml(source: string, citations?: CitationConfig): string {
    const html = remark()
        .use(remarkGfm)
        .use(remarkRehype)
        .use(rehypeHarden)
        .use(rehypeCitations, citations)
        .use(rehypeStringify)
        .processSync(source)
        .toString();
    return sanitize(html);
}

/** Plain agent markdown (reasoning, questions, scratchpad notes). */
export function renderMarkdown(source: string, opts: RenderOptions = {}): string {
    if (!source) return "";
    return memoized(`m\u0000${source}`, opts.memo !== false, () => toHtml(source));
}

/** An answer with citation buttons for the numbers in `sources`. */
export function renderAnswer(
    source: string,
    sources: ReadonlyArray<{ no: number }>,
    opts: RenderAnswerOptions = {},
): string {
    if (!source) return "";
    const valid = new Set(sources.map((s) => s.no));
    // The output depends on the text and, per cited number, on whether it is
    // known and how its pill reads — not on the rest of the registry.
    const cites = citedNumbers(source)
        .map((n) => (valid.has(n) ? `${n}=${opts.label?.(n) ?? n}|${opts.title?.(n) ?? ""}` : `${n}?`))
        .join("\u0001");
    return memoized(`a\u0000${cites}\u0000${source}`, opts.memo !== false, () => toHtml(source, { valid, opts }));
}
