/** KaTeX (MIT) rendering for math widgets and hovers, with the project's own macros. */
import katex from "katex";
import "katex/dist/katex.min.css";

import type { KatexMacros } from "./macros";
import type { MathSpan } from "./structure";

interface Slicer { sliceString(from: number, to?: number): string }

const KATEX_ENV: Record<string, string | null> = {
    equation: null, displaymath: null, align: "align*", flalign: "align*", eqnarray: "align*", alignat: "align*",
    gather: "gather*", multline: "gather*",
};

/** TeX KaTeX can render for a math body: the body for $…$, \[…\], equation; a starred env otherwise. */
export function katexSource(body: string, env: string | null): string {
    const clean = body.replace(/\\(label|tag\*?)\{[^{}]*\}|\\nonumber\b|\\notag\b/g, "");
    const target = env ? KATEX_ENV[env.replace(/\*$/, "")] : null;
    return target ? `\\begin{${target}}${clean}\\end{${target}}` : clean.trim();
}

export function mathTex(doc: Slicer, m: MathSpan): { tex: string; display: boolean } {
    return { tex: katexSource(doc.sliceString(m.bodyFrom, m.bodyTo), m.env), display: m.display || !!m.env };
}

const cache = new Map<string, string | null>();
const CACHE_MAX = 600;

/** KaTeX HTML for `tex`, or null when KaTeX cannot render it (the caller shows the source). */
export function katexHtml(tex: string, display: boolean, macros: KatexMacros, macrosKey = ""): string | null {
    const key = `${display ? "D" : "I"}${macrosKey}\u0000${tex}`;
    if (cache.has(key)) return cache.get(key)!;
    let html: string | null;
    try {
        html = katex.renderToString(tex, {
            displayMode: display, throwOnError: true, strict: "ignore", trust: false, output: "htmlAndMathml",
            macros: { ...macros },
        });
    } catch {
        html = null;
    }
    if (cache.size >= CACHE_MAX) cache.delete(cache.keys().next().value!);
    cache.set(key, html);
    return html;
}

/** Fill `el` with rendered math, or with the raw source (class `lx-math-error`) on failure. */
export function renderMathInto(el: HTMLElement, tex: string, display: boolean, macros: KatexMacros, macrosKey = ""): void {
    const html = katexHtml(tex, display, macros, macrosKey);
    if (html !== null) {
        el.innerHTML = html;
    } else {
        el.textContent = tex;
        el.classList.add("lx-math-error");
    }
}
