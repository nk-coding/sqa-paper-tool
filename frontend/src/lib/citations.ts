/**
 * Citation markers in agent answers (ARCHITECTURE.md §7). Owner: chat.
 *
 * The model cites the source registry as `[Quelle 3]` (EN `[Source 3]`); one
 * bracket may hold a list or ranges, and the word may repeat inside it:
 * `[Quelle 1, 3-4]`, `[Quellen 1–3; 7]`, `[Quelle 16, Quelle 39]`.
 * Mirrors `CITE_RE` in `backend/src/sqa_papers/chat/citations.py` (plus case
 * insensitivity — a lower-case `quelle` is still meant as a citation).
 */
import type { ContextItem, DocKind, Source } from "@/types";

const WORD = String.raw`(?:Quellen?|Sources?)`;
const ITEM = String.raw`\d+(?:\s*[-–]\s*\d+)?`;

/** Ranges wider than this are read as two numbers (`1-9999` is not 9999 sources). */
export const MAX_RANGE = 200;

/**
 * One citation bracket; group 1 is the body after the leading word (expand it
 * with {@link expandCitationBody}). A fresh expression per call, since a global
 * one carries `lastIndex`.
 */
export function citationBracket(): RegExp {
    return new RegExp(
        String.raw`\[\s*${WORD}\s+(${ITEM}(?:\s*[,;]\s*(?:${WORD}\s+)?${ITEM})*)\s*\]`,
        "gi",
    );
}

/** `"1, 3-4, Quelle 7"` → `[1, 3, 4, 7]` — de-duplicated, order kept. */
export function expandCitationBody(body: string): number[] {
    const out: number[] = [];
    const seen = new Set<number>();
    const push = (n: number) => {
        if (!seen.has(n)) {
            seen.add(n);
            out.push(n);
        }
    };
    for (const m of body.matchAll(/(\d+)\s*[-–]\s*(\d+)|(\d+)/g)) {
        if (m[3] !== undefined) {
            push(Number(m[3]));
            continue;
        }
        const a = Number(m[1]);
        const b = Number(m[2]);
        if (Math.abs(b - a) > MAX_RANGE) {
            push(a);
            push(b);
            continue;
        }
        const step = a <= b ? 1 : -1;
        for (let n = a; step > 0 ? n <= b : n >= b; n += step) push(n);
    }
    return out;
}

/** Every source number cited in `text`, first-occurrence order. */
export function citedNumbers(text: string): number[] {
    const out: number[] = [];
    const seen = new Set<number>();
    for (const m of text.matchAll(citationBracket())) {
        for (const n of expandCitationBody(m[1])) {
            if (!seen.has(n)) {
                seen.add(n);
                out.push(n);
            }
        }
    }
    return out;
}

/** A piece of text around citations: plain text, or the valid numbers of one bracket. */
export type CitationSegment = { text: string } | { cite: number[] };

/**
 * Split `text` at its citation brackets. Numbers outside `valid` are dropped;
 * a bracket left without numbers disappears together with the whitespace
 * directly before it (so "Satz [Quelle 9]." becomes "Satz.").
 */
export function splitCitations(text: string, valid: ReadonlySet<number>): CitationSegment[] {
    const out: CitationSegment[] = [];
    let last = 0;
    const pushText = (s: string) => {
        if (!s) return;
        const prev = out[out.length - 1];
        if (prev && "text" in prev) prev.text += s;
        else out.push({ text: s });
    };
    for (const m of text.matchAll(citationBracket())) {
        const at = m.index ?? 0;
        const nrs = expandCitationBody(m[1]).filter((n) => valid.has(n));
        let before = text.slice(last, at);
        if (!nrs.length) before = before.replace(/[ \t]+$/, "");
        pushText(before);
        if (nrs.length) out.push({ cite: nrs });
        last = at + m[0].length;
    }
    pushText(text.slice(last));
    return out;
}

// ---------------------------------------------------------------------------
// Labels — the words are i18n's (`chat.doc.*`, `chat.page*`); these helpers
// only assemble them, so tests and components share one spelling.

export type Translate = (key: string, params?: Record<string, unknown>) => string;

/** "Arbeit" / "Stellungnahme" (EN "Thesis" / "Statement"). */
export function docLabel(t: Translate, kind: DocKind): string {
    return t(`chat.doc.${kind}`);
}

/** "Arbeit S. 12" */
export function sourceLabel(t: Translate, s: Pick<Source, "kind" | "page">): string {
    return `${docLabel(t, s.kind)} ${t("chat.page", { page: s.page })}`;
}

/** "Arbeit S. 12–14" / "Stellungnahme S. 3" */
export function contextLabel(t: Translate, c: ContextItem): string {
    const pages =
        c.page_to && c.page_to !== c.page_from
            ? t("chat.pages", { from: c.page_from, to: c.page_to })
            : t("chat.page", { page: c.page_from });
    return `${docLabel(t, c.kind)} ${pages}`;
}

/** A one-line preview of a longer text (whitespace collapsed, ellipsis). */
export function preview(text: string, max = 90): string {
    const flat = text.replace(/\s+/g, " ").trim();
    return flat.length > max ? `${flat.slice(0, max - 1).trimEnd()}…` : flat;
}
