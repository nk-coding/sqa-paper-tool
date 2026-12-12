/**
 * Monarch grammars for LaTeX and BibTeX, written for this project (clean room: no Overleaf,
 * codemirror-lang-latex, TextMate LaTeX or LaTeX Workshop grammar was used).
 *
 * Token names follow the app's Monaco theme (monaco/theme.ts matches by prefix): `keyword`
 * commands, `keyword.section` + `type.heading` sectioning and its title, `tag` environment
 * names, `math*` everything in math, `variable` keys/labels, `string` verbatim and file paths,
 * `comment`, `delimiter.*` braces. BibTeX: `keyword` entry types, `type` the entry key,
 * `attribute.name` field names, `attribute.value`/`string` values, `variable` @string names.
 */
import type * as Monaco from "monaco-editor";

import { CITE_COMMANDS, REF_COMMANDS } from "./structure";

type Grammar = Monaco.languages.IMonarchLanguage;

const KEY_ARG = [...CITE_COMMANDS, ...REF_COMMANDS, "label", "nocite"].join("|");
const PATH_ARG = "input|include|subfile|includeonly|includegraphics|bibliography|addbibresource|usepackage|RequirePackage|documentclass|graphicspath";
const SECTION = "part|chapter|section|subsection|subsubsection|paragraph|subparagraph";
const VERBATIM_ENVS = "verbatim\\*?|Verbatim|lstlisting|minted|comment|filecontents\\*?";
const MATH_ENVS = "(?:equation|align|gather|multline|flalign|alignat|eqnarray|displaymath|math)\\*?";

/** `{…}` with nesting; `token` for the content, `@pop` at the closing brace. */
const group = (token: string): Monaco.languages.IMonarchLanguageRule[] => [
    [/\\[a-zA-Z@]+/, token === "math" ? "keyword.math" : "keyword"],
    [/\\./, token],
    [/\{/, { token: "delimiter.curly", next: "@push" }],
    [/\}/, { token: "delimiter.curly", next: "@pop" }],
    [/%.*$/, "comment"],
    [/[^\\{}%$]+/, token],
    [/\$/, token],
];

export const latexGrammar: Grammar = {
    defaultToken: "",
    tokenPostfix: ".latex",
    tokenizer: {
        root: [
            [/%\s*(?:#?region|#?endregion)\b.*$/, "comment.region"],
            [/%.*$/, "comment"],
            // \verb|x|, \verb*+x+, \lstinline!x! — the delimiter is any character.
            [/(\\(?:verb\*?|lstinline))([^a-zA-Z\s{])/, [{ token: "keyword" }, { token: "string.verbatim", next: "@verb.$2" }]],
            [new RegExp(`(\\\\begin)(\\s*\\{)(${VERBATIM_ENVS})(\\})`), ["keyword", "delimiter.curly", "tag", { token: "delimiter.curly", next: "@verbatimEnv.$3" }]],
            [new RegExp(`(\\\\begin)(\\s*\\{)(${MATH_ENVS})(\\})`), ["keyword", "delimiter.curly", "tag", { token: "delimiter.curly", next: "@mathEnv.$3" }]],
            [/(\\(?:begin|end))(\s*\{)([^{}]*)(\})/, ["keyword", "delimiter.curly", "tag", "delimiter.curly"]],
            [new RegExp(`(\\\\(?:${SECTION})\\*?)(\\s*)(?=[\\[{])`), ["keyword.section", { token: "", next: "@sectionArgs" }]],
            [new RegExp(`(\\\\(?:${KEY_ARG})\\*?)(?=\\s*[\\[{])`), { token: "keyword", next: "@keyArgs" }],
            [new RegExp(`(\\\\(?:${PATH_ARG})\\*?)(?=\\s*[\\[{])`), { token: "keyword", next: "@pathArgs" }],
            [/\$\$/, { token: "delimiter.math", next: "@mathDisplayDollar" }],
            [/\$/, { token: "delimiter.math", next: "@mathInline" }],
            [/\\\[/, { token: "delimiter.math", next: "@mathBracket" }],
            [/\\\(/, { token: "delimiter.math", next: "@mathParen" }],
            [/\\[a-zA-Z@]+\*?/, "keyword"],
            [/\\./, "keyword.escape"],
            [/[{}]/, "delimiter.curly"],
            [/[[\]]/, "delimiter.square"],
            [/[&~^_#]/, "delimiter"],
            [/[^\\%${}[\]&~^_#]+/, ""],
        ],
        verb: [
            [/./, { cases: { "$0==$S2": { token: "string.verbatim", next: "@pop" }, "@default": "string.verbatim" } }],
        ],
        verbatimEnv: [
            [/(\\end)(\s*\{)([^{}]*)(\})/, {
                cases: {
                    "$3==$S2": ["keyword", "delimiter.curly", "tag", { token: "delimiter.curly", next: "@pop" }],
                    "@default": ["string.verbatim", "string.verbatim", "string.verbatim", "string.verbatim"],
                },
            }],
            [/[^\\]+/, "string.verbatim"],
            [/\\/, "string.verbatim"],
        ],
        mathEnv: [
            [/(\\end)(\s*\{)([^{}]*)(\})/, {
                cases: {
                    "$3==$S2": ["keyword", "delimiter.curly", "tag", { token: "delimiter.curly", next: "@pop" }],
                    "@default": ["keyword.math", "math", "math", "math"],
                },
            }],
            { include: "@mathCommon" },
        ],
        mathInline: [[/\$/, { token: "delimiter.math", next: "@pop" }], { include: "@mathCommon" }],
        mathDisplayDollar: [[/\$\$/, { token: "delimiter.math", next: "@pop" }], { include: "@mathCommon" }],
        mathBracket: [[/\\\]/, { token: "delimiter.math", next: "@pop" }], { include: "@mathCommon" }],
        mathParen: [[/\\\)/, { token: "delimiter.math", next: "@pop" }], { include: "@mathCommon" }],
        mathCommon: [
            [/%.*$/, "comment"],
            [/(\\(?:label|tag\*?))(\s*\{)([^{}]*)(\})/, ["keyword.math", "delimiter.curly", "variable.key", "delimiter.curly"]],
            [/\\[a-zA-Z@]+/, "keyword.math"],
            [/\\./, "keyword.math"],
            [/[{}]/, "delimiter.curly.math"],
            [/[^\\%${}]+/, "math"],
            [/\$/, "math"],
        ],
        sectionArgs: [
            [/\[/, { token: "delimiter.square", next: "@optionalArg" }],
            [/\{/, { token: "delimiter.curly", switchTo: "@sectionTitle" }],
            [/\s+/, ""],
            [/./, { token: "@rematch", next: "@pop" }],
        ],
        sectionTitle: [
            [/\$/, { token: "delimiter.math", next: "@mathInline" }],
            ...group("type.heading"),
        ],
        keyArgs: [
            [/\[/, { token: "delimiter.square", next: "@optionalArg" }],
            [/\{/, { token: "delimiter.curly", switchTo: "@keyGroup" }],
            [/\s+/, ""],
            [/./, { token: "@rematch", next: "@pop" }],
        ],
        keyGroup: [
            [/\}/, { token: "delimiter.curly", next: "@pop" }],
            [/,/, "delimiter"],
            [/[^,}]+/, "variable.key"],
        ],
        pathArgs: [
            [/\[/, { token: "delimiter.square", next: "@optionalArg" }],
            [/\{/, { token: "delimiter.curly", switchTo: "@pathGroup" }],
            [/\s+/, ""],
            [/./, { token: "@rematch", next: "@pop" }],
        ],
        pathGroup: [
            [/\}/, { token: "delimiter.curly", next: "@pop" }],
            [/,/, "delimiter"],
            [/[^,}]+/, "string.path"],
        ],
        optionalArg: [
            [/\]/, { token: "delimiter.square", next: "@pop" }],
            [/\{/, { token: "delimiter.curly", next: "@braceInOptional" }],
            [/\\[a-zA-Z@]+/, "keyword"],
            [/[^\]{\\]+/, "attribute.value"],
            [/\\./, "attribute.value"],
        ],
        braceInOptional: group("attribute.value"),
    },
};

export const bibtexGrammar: Grammar = {
    defaultToken: "comment",
    tokenPostfix: ".bibtex",
    ignoreCase: true,
    tokenizer: {
        // Outside entries everything is a comment (as for BibTeX itself).
        root: [
            [/(@\s*comment)(\s*)(\{)/, ["keyword", "", { token: "delimiter.curly", next: "@commentBody" }]],
            [/(@\s*string)(\s*)([{(])/, ["keyword", "", { token: "delimiter.curly", next: "@entryFields" }]],
            [/(@\s*preamble)(\s*)([{(])/, ["keyword", "", { token: "delimiter.curly", next: "@entryFields" }]],
            [/(@\s*[a-z]+)(\s*)([{(])(\s*)([^,\s{}()"=#]+)/, ["keyword", "", "delimiter.curly", "", { token: "type.key", next: "@entryFields" }]],
            [/(@\s*[a-z]+)(\s*)([{(])/, ["keyword", "", { token: "delimiter.curly", next: "@entryFields" }]],
            [/[^@]+/, "comment"],
            [/@/, "comment"],
        ],
        commentBody: [
            [/\{/, { token: "comment", next: "@commentNested" }],
            [/\}/, { token: "delimiter.curly", next: "@pop" }],
            [/[^{}]+/, "comment"],
        ],
        commentNested: [
            [/\{/, { token: "comment", next: "@push" }],
            [/\}/, { token: "comment", next: "@pop" }],
            [/[^{}]+/, "comment"],
        ],
        entryFields: [
            [/\s+/, ""],
            [/[})]/, { token: "delimiter.curly", next: "@pop" }],
            [/,/, "delimiter"],
            [/#/, "delimiter"],
            [/=/, "delimiter"],
            [/\{/, { token: "delimiter.curly", next: "@bracedValue" }],
            [/"/, { token: "string.quote", next: "@quotedValue" }],
            [/\d+/, "number"],
            [/([a-z_][\w\-:.+]*)(\s*)(?==)/, ["attribute.name", ""]],
            [/[^,\s{}()"=#]+/, "variable"],
        ],
        bracedValue: [
            [/\{/, { token: "attribute.value", next: "@bracedValue" }],
            [/\}/, { token: "delimiter.curly", next: "@pop" }],
            [/\\./, "attribute.value"],
            [/[^{}\\]+/, "attribute.value"],
        ],
        quotedValue: [
            [/"/, { token: "string.quote", next: "@pop" }],
            [/\{/, { token: "attribute.value", next: "@bracedInQuote" }],
            [/\\./, "attribute.value"],
            [/[^"{\\]+/, "attribute.value"],
        ],
        bracedInQuote: [
            [/\{/, { token: "attribute.value", next: "@push" }],
            [/\}/, { token: "attribute.value", next: "@pop" }],
            [/[^{}]+/, "attribute.value"],
        ],
    },
};

export const latexConfiguration: Monaco.languages.LanguageConfiguration = {
    comments: { lineComment: "%" },
    brackets: [["{", "}"], ["[", "]"], ["(", ")"]],
    autoClosingPairs: [
        { open: "{", close: "}" },
        { open: "[", close: "]" },
        { open: "(", close: ")" },
        { open: "$", close: "$", notIn: ["comment", "string"] },
        { open: "`", close: "'", notIn: ["comment", "string"] },
    ],
    autoCloseBefore: ";:.,=}])>$ \n\t",
    surroundingPairs: [
        { open: "{", close: "}" },
        { open: "[", close: "]" },
        { open: "(", close: ")" },
        { open: "$", close: "$" },
        { open: "`", close: "'" },
    ],
    folding: {
        markers: { start: /^\s*%\s*#?region\b|\\begin\{/, end: /^\s*%\s*#?endregion\b|\\end\{/ },
    },
    indentationRules: {
        increaseIndentPattern: /\\begin\{(?!document\})[^{}]*\}/,
        decreaseIndentPattern: /^\s*\\end\{(?!document\})/,
    },
    wordPattern: /\\?[A-Za-z@À-ɏ]+\*?|-?\d+(?:\.\d+)?/,
};

export const bibtexConfiguration: Monaco.languages.LanguageConfiguration = {
    comments: { lineComment: "%" },
    brackets: [["{", "}"], ["(", ")"]],
    autoClosingPairs: [
        { open: "{", close: "}" },
        { open: "(", close: ")" },
        { open: '"', close: '"', notIn: ["string"] },
    ],
    surroundingPairs: [
        { open: "{", close: "}" },
        { open: '"', close: '"' },
    ],
    wordPattern: /[^\s,{}()"=#@]+/,
};
