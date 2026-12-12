/**
 * LaTeX document structure extracted from a @unified-latex parse (MIT): outline, labels,
 * citation/reference sites, includes, floats, math ranges, environments and macro
 * definitions. Pure and DOM-free, so it runs in the parser worker and in tests.
 *
 * unified-latex positions only cover a macro's name, so argument ranges are recovered by
 * scanning the source along the argument list the parser attached.
 */
import type * as Ast from "@unified-latex/unified-latex-types";
import { getParser } from "@unified-latex/unified-latex-util-parse";

import { findClose, lineOf, lineStarts, lineTextAt, plainText, skipSpace, splitKeys } from "./scan";
import {
    CITE_COMMANDS, FLOAT_ENVS, FORMAT_COMMANDS, INCLUDE_COMMANDS, MATH_ENVS, REF_COMMANDS, SECTION_LEVELS,
    emptyStructure, lastArg,
    type ArgSpan, type FloatInfo, type KeySite, type LabelInfo, type LatexStructure, type MacroDef, type MacroSite, type Span,
} from "./structure";

const DEFINE_COMMANDS = new Set(["newcommand", "renewcommand", "providecommand", "DeclareMathOperator"]);
const DEF_COMMANDS = new Set(["def", "gdef", "edef", "xdef"]);
const CITE_SET = new Set(CITE_COMMANDS);
const REF_SET = new Set(REF_COMMANDS);
const INCLUDE_SET = new Set(INCLUDE_COMMANDS);

function signatures(): Record<string, { signature: string }> {
    const sig: Record<string, { signature: string }> = {};
    for (const c of CITE_COMMANDS) sig[c] = { signature: "s o o m" };
    for (const c of REF_COMMANDS) sig[c] = { signature: "s m" };
    for (const c of [...INCLUDE_COMMANDS, "label", "graphicspath", "date", "bibliography", ...FORMAT_COMMANDS]) sig[c] = { signature: "m" };
    Object.assign(sig, {
        includegraphics: { signature: "s o o m" }, title: { signature: "o m" }, author: { signature: "o m" },
        caption: { signature: "o m" }, DeclareMathOperator: { signature: "s m m" }, addbibresource: { signature: "o m" },
    });
    return sig;
}

let parser: ReturnType<typeof getParser> | null = null;

interface Scope { inMath: boolean; float: FloatInfo | null }
interface Extraction { src: string; starts: number[]; out: LatexStructure; floatLabels: [LabelInfo, FloatInfo][] }

/** Parse `src` and extract its structure. Never throws: a parser failure yields an empty structure with `error`. */
export function extractStructure(src: string): LatexStructure {
    let ast: Ast.Root;
    try {
        parser ??= getParser({ macros: signatures() });
        ast = parser.parse(src);
    } catch (err) {
        return emptyStructure(src.length, err instanceof Error ? err.message : String(err));
    }
    const x: Extraction = { src, starts: lineStarts(src), out: emptyStructure(src.length), floatLabels: [] };
    visitNodes(ast.content, { inMath: false, float: null }, x);
    // A float's label reads best as its caption (which may come after the label).
    for (const [label, float] of x.floatLabels) if (float.caption) label.context = float.caption;
    return x.out;
}

function visitNodes(nodes: Ast.Node[] | undefined, scope: Scope, x: Extraction): void {
    for (const node of nodes ?? []) visitNode(node, scope, x);
}

function visitNode(node: Ast.Node, scope: Scope, x: Extraction): void {
    switch (node.type) {
        case "macro":
            return onMacro(node, scope, x);
        case "environment":
        case "mathenv":
            return onEnv(node, scope, x);
        case "inlinemath":
        case "displaymath":
            return onMath(node, scope, x);
        case "comment":
            if (node.position) x.out.comments.push({ from: node.position.start.offset, to: node.position.end.offset });
            return;
        case "group":
            return visitNodes(node.content, scope, x);
        default:
            return;
    }
}

// ---------------------------------------------------------------------------- arguments

interface ArgScan { span?: ArgSpan; star?: boolean; end: number }

function argRange(src: string, cur: number, arg: Ast.Argument): ArgScan | null {
    const content = arg.content ?? [];
    if (!arg.openMark && content.length === 0) return null;
    const i = skipSpace(src, cur);
    if ((arg.openMark === "{" || arg.openMark === "[") && src[i] === arg.openMark) {
        const close = findClose(src, i);
        if (close < 0) return null;
        return { span: { open: arg.openMark, argFrom: i + 1, argTo: close }, end: close + 1 };
    }
    const located = content.filter((n) => n.position);
    if (!located.length) return null;
    const from = located[0].position!.start.offset;
    const to = located[located.length - 1].position!.end.offset;
    if (!arg.openMark && src.slice(from, to) === "*") return { star: true, end: to };
    return { span: { open: "{", argFrom: from, argTo: to }, end: to };
}

/** Walk the attached arguments from `cur`; returns the spans, star flag and the end offset. */
function scanArgs(src: string, cur: number, args: Ast.Argument[] | undefined, skipBodies: boolean) {
    const spans: ArgSpan[] = [];
    let starred = false;
    for (const arg of args ?? []) {
        if (skipBodies && arg.openMark === "") continue;
        const r = argRange(src, cur, arg);
        if (!r) continue;
        if (r.star) starred = true;
        else if (r.span) spans.push(r.span);
        cur = r.end;
    }
    return { spans, starred, end: cur };
}

function macroSite(node: Ast.Macro, x: Extraction): MacroSite | null {
    if (!node.position) return null;
    const from = node.position.start.offset;
    // \item's body is attached as an argument without delimiters — it is not part of the command.
    const scanned = scanArgs(x.src, node.position.end.offset, node.args, node.content === "item");
    return { name: node.content, from, to: scanned.end, starred: scanned.starred, args: scanned.spans, line: lineOf(x.starts, from) };
}

const argText = (x: Extraction, a: ArgSpan | null) => (a ? x.src.slice(a.argFrom, a.argTo) : "");

// ---------------------------------------------------------------------------- macros

function onMacro(node: Ast.Macro, scope: Scope, x: Extraction): void {
    const site = macroSite(node, x);
    if (site) recordMacro(site, scope, x);
    for (const arg of node.args ?? []) visitNodes(arg.content, scope, x);
}

function recordMacro(site: MacroSite, scope: Scope, x: Extraction): void {
    const { name } = site;
    const out = x.out;
    if (name in SECTION_LEVELS) addSection(site, x);
    else if (name === "label") addLabel(site, scope, x);
    else if (CITE_SET.has(name) || REF_SET.has(name)) (CITE_SET.has(name) ? out.cites : out.refs).push(keySite(site, x));
    else if (INCLUDE_SET.has(name)) out.includes.push({ cmd: name, path: argText(x, lastArg(site)).trim(), from: site.from, to: site.to, line: site.line });
    else if (DEFINE_COMMANDS.has(name)) addMacroDef(site, x);
    else if (DEF_COMMANDS.has(name)) addPlainDef(site.from, x);
    else if (name === "documentclass") out.documentClass ??= argText(x, lastArg(site)).trim();
    if (name === "caption" && scope.float) scope.float.caption = plainText(argText(x, lastArg(site)));
}

function addSection(site: MacroSite, x: Extraction): void {
    const title = lastArg(site);
    if (!title) return;
    x.out.sections.push({
        cmd: site.name, level: SECTION_LEVELS[site.name], starred: site.starred, title: plainText(argText(x, title)),
        titleFrom: title.argFrom, titleTo: title.argTo, from: site.from, to: site.to, line: site.line,
    });
}

function addLabel(site: MacroSite, scope: Scope, x: Extraction): void {
    const name = argText(x, lastArg(site)).trim();
    if (!name) return;
    const label: LabelInfo = { name, from: site.from, to: site.to, line: site.line, context: labelContext(x.src, site.from) };
    if (scope.float) {
        scope.float.label ??= name;
        x.floatLabels.push([label, scope.float]);
    }
    x.out.labels.push(label);
}

function labelContext(src: string, pos: number): string {
    let text = plainText(lineTextAt(src, pos));
    if (!text) {
        const lineStart = src.lastIndexOf("\n", pos - 1);
        if (lineStart > 0) text = plainText(lineTextAt(src, lineStart - 1));
    }
    return text.length > 160 ? `${text.slice(0, 157)}…` : text;
}

function keySite(site: MacroSite, x: Extraction): KeySite {
    const arg = lastArg(site);
    const raw = argText(x, arg);
    return {
        cmd: site.name, keys: splitKeys(raw).map((k) => k.key), from: site.from, to: site.to,
        argFrom: arg?.argFrom ?? site.to, argTo: arg?.argTo ?? site.to, line: site.line,
    };
}

function addMacroDef(site: MacroSite, x: Extraction): void {
    const braces = site.args.filter((a) => a.open === "{");
    if (braces.length < 2) return;
    const name = argText(x, braces[0]).trim();
    if (!/^\\[a-zA-Z@]+$/.test(name)) return;
    const body = argText(x, braces[braces.length - 1]);
    if (site.name === "DeclareMathOperator") {
        x.out.macros.push({ name, body: `\\operatorname${site.starred ? "*" : ""}{${body}}` });
        return;
    }
    // \newcommand{\name}[nargs][default]{body}: the brackets between the name and the body.
    const brackets = site.args.filter((a) => a.open === "[" && a.argFrom > braces[0].argTo && a.argTo < braces[braces.length - 1].argFrom);
    const def: MacroDef = { name, body };
    const nargs = Number.parseInt(argText(x, brackets[0] ?? null).trim(), 10);
    if (nargs > 0 && nargs <= 9) def.nargs = nargs;
    if (def.nargs && brackets.length > 1) def.optional = argText(x, brackets[1]);
    x.out.macros.push(def);
}

/** `\def\name{body}` or `\def\name#1#2{body}` (undelimited parameters only; anything fancier is skipped). */
function addPlainDef(from: number, x: Extraction): void {
    const head = /^\\[gex]?def\s*(\\[a-zA-Z@]+)\s*((?:#[1-9])*)\s*\{/.exec(x.src.slice(from, from + 200));
    if (!head) return;
    const open = from + head[0].length - 1;
    const close = findClose(x.src, open);
    if (close < 0) return;
    const params = head[2].length / 2;
    const def: MacroDef = { name: head[1], body: x.src.slice(open + 1, close) };
    if (params) def.nargs = params;
    x.out.macros.push(def);
}

// ---------------------------------------------------------------------------- environments and math

function envName(node: Ast.Environment): string {
    const env = (node as { env: unknown }).env;
    if (typeof env === "string") return env;
    return env && typeof env === "object" && "content" in env ? String((env as { content: unknown }).content) : "";
}

function onEnv(node: Ast.Environment, scope: Scope, x: Extraction): void {
    if (!node.position) return visitNodes(node.content, scope, x);
    const name = envName(node);
    const from = node.position.start.offset;
    const to = node.position.end.offset;
    let beginTo = skipSpace(x.src, from + "\\begin".length);
    if (x.src[beginTo] === "{") beginTo = findClose(x.src, beginTo) + 1 || beginTo;
    beginTo = scanArgs(x.src, beginTo, node.args, false).end;
    const endAt = x.src.lastIndexOf("\\end", to - 1);
    const endFrom = endAt >= beginTo ? endAt : to;
    x.out.envs.push({ name, from, to, beginTo, endFrom, line: lineOf(x.starts, from) });
    visitNodes(node.content, childScope(name, { from, to, beginTo, endFrom }, scope, x), x);
}

function childScope(name: string, env: Span & { beginTo: number; endFrom: number }, scope: Scope, x: Extraction): Scope {
    if (MATH_ENVS.has(name)) {
        x.out.math.push({ display: true, env: name, from: env.from, to: env.to, bodyFrom: env.beginTo, bodyTo: env.endFrom });
        return { ...scope, inMath: true };
    }
    if (FLOAT_ENVS.has(name)) {
        const float: FloatInfo = { env: name, from: env.from, to: env.to, line: lineOf(x.starts, env.from), caption: null, label: null };
        x.out.floats.push(float);
        return { ...scope, float };
    }
    return scope;
}

function onMath(node: Ast.InlineMath | Ast.DisplayMath, scope: Scope, x: Extraction): void {
    if (node.position) {
        const from = node.position.start.offset;
        const to = node.position.end.offset;
        const d = x.src.startsWith("$", from) && !x.src.startsWith("$$", from) ? 1 : 2;
        x.out.math.push({ display: node.type === "displaymath", env: null, from, to, bodyFrom: from + d, bodyTo: Math.max(from + d, to - d) });
    }
    visitNodes(node.content, { ...scope, inMath: true }, x);
}
