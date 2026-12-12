/**
 * LaTeX document structure: types, command/environment tables and position helpers.
 * Deliberately free of the parser so the editor bundle stays small; parsing lives in
 * extract.ts (run in the worker).
 */

export interface Span { from: number; to: number }
/** An argument's content range (inside the delimiters). */
export interface ArgSpan { open: "{" | "["; argFrom: number; argTo: number }
export interface MacroSite extends Span { name: string; starred: boolean; args: ArgSpan[]; line: number }
export interface SectionInfo extends Span {
    cmd: string; level: number; starred: boolean; title: string; titleFrom: number; titleTo: number; line: number;
}
export interface LabelInfo extends Span { name: string; line: number; context: string }
export interface KeySite extends Span { cmd: string; keys: string[]; argFrom: number; argTo: number; line: number }
export interface IncludeInfo extends Span { cmd: string; path: string; line: number }
export interface FloatInfo extends Span { env: string; line: number; caption: string | null; label: string | null }
export interface MathSpan extends Span { display: boolean; env: string | null; bodyFrom: number; bodyTo: number }
export interface EnvSpan extends Span { name: string; beginTo: number; endFrom: number; line: number }
/** A macro definition (\newcommand, \def, \DeclareMathOperator): `nargs` parameters, the first optional with default `optional`. */
export interface MacroDef { name: string; body: string; nargs?: number; optional?: string }

export interface LatexStructure {
    length: number;
    sections: SectionInfo[];
    labels: LabelInfo[];
    refs: KeySite[];
    cites: KeySite[];
    includes: IncludeInfo[];
    floats: FloatInfo[];
    math: MathSpan[];
    envs: EnvSpan[];
    comments: Span[];
    macros: MacroDef[];
    /** Argument of \documentclass (marks a main file), else null. */
    documentClass: string | null;
    error: string | null;
}

export const SECTION_LEVELS: Record<string, number> = {
    part: 0, chapter: 1, section: 2, subsection: 3, subsubsection: 4, paragraph: 5, subparagraph: 6,
};
export const CITE_COMMANDS = [
    "cite", "citep", "citet", "citealp", "citealt", "citeauthor", "citeyear", "citeyearpar", "citenum", "nocite",
    "parencite", "Parencite", "textcite", "Textcite", "autocite", "Autocite", "footcite", "smartcite", "supercite",
    "fullcite", "Cite",
];
export const REF_COMMANDS = [
    "ref", "pageref", "eqref", "autoref", "Autoref", "nameref", "cref", "Cref", "cpageref", "Cpageref", "vref", "labelcref",
];
export const INCLUDE_COMMANDS = ["input", "include", "subfile"];
export const FORMAT_COMMANDS = ["textbf", "textit", "emph", "underline", "texttt", "textsc", "textsf"];
export const MATH_ENVS = new Set(
    ["equation", "align", "gather", "multline", "flalign", "alignat", "eqnarray", "displaymath"].flatMap((n) => [n, `${n}*`]),
);
export const FLOAT_ENVS = new Set(["figure", "figure*", "table", "table*", "wrapfigure", "wraptable"]);
export function emptyStructure(length = 0, error: string | null = null): LatexStructure {
    return {
        length, sections: [], labels: [], refs: [], cites: [], includes: [], floats: [], math: [], envs: [],
        comments: [], macros: [], documentClass: null, error,
    };
}

export function lastArg(site: { args: ArgSpan[] }, open: "{" | "[" = "{"): ArgSpan | null {
    for (let i = site.args.length - 1; i >= 0; i--) if (site.args[i].open === open) return site.args[i];
    return null;
}

// ---------------------------------------------------------------------------- mapping

type PosMap = (pos: number, assoc: number) => number;

/**
 * Map one item. Outer bounds shrink away from text typed at their edge (from: +1, to: -1);
 * inner bounds (argument, title, body) grow with it. Items ending before `first` (the first
 * changed offset) are reused unchanged, so typing near the end of a long file stays cheap.
 */
function mapItem<T extends Span>(x: T, m: PosMap, first: number): T {
    if (x.to < first) return x;
    const out = { ...x, from: m(x.from, 1), to: m(x.to, -1) } as unknown as Record<string, unknown>;
    const r = x as unknown as Record<string, unknown>;
    for (const [key, assoc] of INNER_KEYS) if (typeof r[key] === "number") out[key] = m(r[key] as number, assoc);
    if (Array.isArray(r.args)) out.args = (r.args as ArgSpan[]).map((a) => ({ ...a, argFrom: m(a.argFrom, -1), argTo: m(a.argTo, 1) }));
    return out as T;
}

const INNER_KEYS: [string, number][] = [
    ["titleFrom", -1], ["titleTo", 1], ["argFrom", -1], ["argTo", 1], ["bodyFrom", -1], ["bodyTo", 1], ["beginTo", -1], ["endFrom", 1],
];

/** Map every position of `s` through a document change (`map`, e.g. docs.ts `mapOffset`); `first` = first changed offset. */
export function mapStructure(s: LatexStructure, map: PosMap, newLength: number, first = 0): LatexStructure {
    const m: PosMap = (p, a) => (p < first ? p : map(p, a));
    const list = <T extends Span>(items: T[]) => items.map((x) => mapItem(x, m, first));
    return {
        ...s, length: newLength, sections: list(s.sections), labels: list(s.labels), refs: list(s.refs), cites: list(s.cites),
        includes: list(s.includes), floats: list(s.floats), math: list(s.math), envs: list(s.envs),
        comments: list(s.comments),
    };
}
