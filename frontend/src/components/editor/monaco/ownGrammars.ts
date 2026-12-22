/**
 * Small Monarch grammars of our own, for languages Monaco has none for and whose TextMate grammar
 * cannot be used (`textmateLanguages.ts`): TOML's and MATLAB's name no licence, OCaml's gives its tokens
 * names no theme knows. Plus file names Monaco's list misses for languages it does have.
 */
import type * as Monaco from "monaco-editor/editor/editor.api.js";

type Grammar = Monaco.languages.IMonarchLanguage;
interface OwnLanguage extends Monaco.languages.ILanguageExtensionPoint {
    grammar: Grammar;
    comments: Monaco.languages.CommentRule;
}

const NUMBER: [RegExp, string] = [/\b\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?\b/, "number"];

const TOML: Grammar = {
    tokenPostfix: ".toml",
    tokenizer: {
        root: [
            [/^\s*\[\[?[^\]#]*\]\]?/, "type"],
            [/(?:"(?:[^"\\]|\\.)*"|'[^']*'|[\w-]+)(?:\s*\.\s*(?:"(?:[^"\\]|\\.)*"|'[^']*'|[\w-]+))*(?=\s*=)/, "attribute.name"],
            [/#.*$/, "comment"],
            [/"""/, "string", "@basic"],
            [/'''/, "string", "@literal"],
            [/"(?:[^"\\]|\\.)*"/, "string"],
            [/'[^']*'/, "string"],
            [/\b(?:true|false)\b/, "keyword"],
            [/\d{4}-\d\d-\d\d(?:[Tt ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:[Zz]|[+-]\d\d:\d\d)?)?|\d\d:\d\d(?::\d\d(?:\.\d+)?)?/, "number"],
            [/0x[\da-fA-F_]+|0o[0-7_]+|0b[01_]+|[+-]?\b(?:inf|nan)\b/, "number"],
            NUMBER,
            [/[{}[\],=.]/, "delimiter"],
        ],
        basic: [[/[^"\\]+/, "string"], [/\\./, "string"], [/"""/, "string", "@pop"], [/["\\]/, "string"]],
        literal: [[/[^']+/, "string"], [/'''/, "string", "@pop"], [/'/, "string"]],
    },
};

const MATLAB: Grammar = {
    tokenPostfix: ".matlab",
    keywords: ["arguments", "break", "case", "catch", "classdef", "continue", "else", "elseif", "end", "enumeration", "events", "for", "function",
        "global", "if", "methods", "otherwise", "parfor", "persistent", "properties", "return", "spmd", "switch", "try", "while", "true", "false"],
    tokenizer: {
        root: [
            [/^\s*%\{\s*$/, "comment", "@block"],
            [/%.*$/, "comment"],
            [/\.\.\..*$/, "comment"],
            // After a value ' transposes; anywhere else it opens a string.
            [/[a-zA-Z]\w*(?='+)/, { cases: { "@keywords": "keyword", "@default": { token: "", next: "@transpose" } } }],
            [/[a-zA-Z]\w*/, { cases: { "@keywords": "keyword", "@default": "" } }],
            [/(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?[ij]?(?='+)/, "number", "@transpose"],
            [/(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?[ij]?/, "number"],
            [/[)\]}](?='+)/, "delimiter", "@transpose"],
            [/"(?:[^"]|"")*"/, "string"],
            [/'(?:[^']|'')*'/, "string"],
            [/\.?[*^/\\']|[+\-=<>~&|:@]/, "operator"],
            [/[()[\]{},;.]/, "delimiter"],
        ],
        transpose: [[/'+/, "operator", "@pop"]],
        block: [[/^\s*%\{\s*$/, "comment", "@push"], [/^\s*%\}\s*$/, "comment", "@pop"], [/.+/, "comment"]],
    },
};

const OCAML: Grammar = {
    tokenPostfix: ".ocaml",
    keywords: ["and", "as", "assert", "begin", "class", "constraint", "do", "done", "downto", "else", "end", "exception", "external", "false", "for",
        "fun", "function", "functor", "if", "in", "include", "inherit", "initializer", "lazy", "let", "match", "method", "module", "mutable", "new",
        "nonrec", "object", "of", "open", "private", "rec", "sig", "struct", "then", "to", "true", "try", "type", "val", "virtual", "when", "while",
        "with", "mod", "land", "lor", "lxor", "lsl", "lsr", "asr"],
    tokenizer: {
        root: [
            [/\(\*(?!\))/, "comment", "@comment"],
            [/"/, "string", "@string"],
            [/\{(\w*)\|/, { token: "string", next: "@quoted.$1" }],
            [/'(?:[^'\\]|\\(?:[\\'"ntbr ]|\d{3}|x[\da-fA-F]{2}))'/, "string"],
            [/'[a-z_]\w*/, "type"],
            [/[A-Z][\w']*/, "type"],
            [/[a-z_][\w']*/, { cases: { "@keywords": "keyword", "@default": "" } }],
            [/0[xX][\da-fA-F_]+|0[oO][0-7_]+|0[bB][01_]+/, "number"],
            NUMBER,
            [/[-+*/=<>@^|&!:~?$%#]+/, "operator"],
            [/[()[\]{},;.]/, "delimiter"],
        ],
        comment: [[/[^(*]+/, "comment"], [/\(\*/, "comment", "@push"], [/\*\)/, "comment", "@pop"], [/[(*]/, "comment"]],
        string: [[/[^"\\]+/, "string"], [/\\./, "string"], [/\\$/, "string"], [/"/, "string", "@pop"]],
        quoted: [
            [/[^|]+/, "string"],
            [/\|(\w*)\}/, { cases: { "$1==$S2": { token: "string", next: "@pop" }, "@default": "string" } }],
            [/\|/, "string"],
        ],
    },
};

export const OWN_LANGUAGES: OwnLanguage[] = [
    { id: "toml", aliases: ["TOML"], extensions: [".toml"], filenames: ["Cargo.lock", "poetry.lock", "uv.lock", "Pipfile"], comments: { lineComment: "#" }, grammar: TOML },
    { id: "matlab", aliases: ["MATLAB"], extensions: [".m"], comments: { lineComment: "%", blockComment: ["%{", "%}"] }, grammar: MATLAB },
    { id: "ocaml", aliases: ["OCaml"], extensions: [".ml", ".mli"], comments: { blockComment: ["(*", "*)"] }, grammar: OCAML },
];

/** More file names for languages registered elsewhere (registering an id again adds to it). */
export const MORE_FILES: { id: string; extensions?: string[]; filenames?: string[] }[] = [
    { id: "shell", extensions: [".zsh", ".ksh", ".bats"], filenames: [".bashrc", ".zshrc", ".profile", ".bash_profile"] },
    { id: "ini", extensions: [".cfg", ".conf"], filenames: [".editorconfig", ".npmrc"] },
    { id: "json", extensions: [".ipynb"] },
    { id: "dockerfile", filenames: ["Containerfile"] },
];

export function registerOwnGrammars(monaco: typeof Monaco): void {
    for (const { grammar, comments, ...language } of OWN_LANGUAGES) {
        monaco.languages.register(language);
        monaco.languages.setMonarchTokensProvider(language.id, grammar);
        monaco.languages.setLanguageConfiguration(language.id, { comments, brackets: [["{", "}"], ["[", "]"], ["(", ")"]] });
    }
    MORE_FILES.forEach((files) => monaco.languages.register(files));
}
