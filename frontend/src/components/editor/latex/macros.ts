/**
 * The project's macro definitions (\newcommand with an optional default argument, \def,
 * \DeclareMathOperator) as a KaTeX macro table. Pure: no KaTeX import, so the project index
 * can build it without pulling in the renderer.
 */
import type { MacroDef } from "./structure";

/** The part of KaTeX's macro expander a function macro uses (stable since KaTeX 0.13). */
interface Token { text: string }
interface MacroContext {
    future(): Token;
    popToken(): Token;
    consumeSpaces(): void;
    consumeArg(delims?: string[] | null): { tokens: Token[] };
}
type FunctionMacro = (context: MacroContext) => string;
export type KatexMacros = Record<string, string | FunctionMacro>;

/** Tokens (KaTeX keeps them in reverse order) back to source text; control words keep a separating space. */
function tokensText(reversed: Token[]): string {
    return [...reversed].reverse().map((t) => (/^\\[a-zA-Z@]+$/.test(t.text) ? `${t.text} ` : t.text)).join("");
}

/** `body` with `#k` replaced by `args[k-1]` as TeX does (no added braces; `##` is left alone). */
export function substituteArgs(body: string, args: string[]): string {
    return body.replace(/##|#([1-9])/g, (m, k: string | undefined) => (k ? (args[Number(k) - 1] ?? "") : m));
}

/** Whether KaTeX's own string macros count the parameters right: it stops at the first unused `#k`. */
function stringMacroFits(def: MacroDef): boolean {
    const n = def.nargs ?? 0;
    for (let k = 1; k <= n; k++) if (!def.body.includes(`#${k}`)) return false;
    return true;
}

/** A macro that reads its own arguments: an optional `[...]` first (else the default), then the rest. */
function functionMacro(def: MacroDef): FunctionMacro {
    const n = def.nargs ?? 0;
    const hasOptional = def.optional !== undefined;
    return (context) => {
        const args: string[] = [];
        if (hasOptional) {
            context.consumeSpaces();
            if (context.future().text === "[") {
                context.popToken();
                args.push(tokensText(context.consumeArg(["]"]).tokens));
            } else {
                args.push(def.optional!);
            }
        }
        while (args.length < n) args.push(tokensText(context.consumeArg().tokens));
        return substituteArgs(def.body, args);
    };
}

/**
 * KaTeX macro table for the project's definitions (later definitions win). KaTeX has no
 * optional arguments for macros, so those (and bodies that skip a parameter) become function
 * macros; everything else stays a plain string KaTeX expands itself.
 */
export function katexMacros(defs: Iterable<MacroDef>): KatexMacros {
    const out: KatexMacros = {};
    for (const def of defs) {
        out[def.name] = def.optional === undefined && stringMacroFits(def) ? def.body : functionMacro(def);
    }
    return out;
}

/** Stable key of a set of macro definitions (part of the render cache key and widget equality). */
export function macrosKey(defs: Iterable<MacroDef>): string {
    return [...defs].map((d) => `${d.name}[${d.nargs ?? 0}]${d.optional === undefined ? "" : `[${d.optional}]`}=${d.body}`).join("\u0001");
}
