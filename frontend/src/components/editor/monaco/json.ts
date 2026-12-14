/**
 * JSON highlighting without Monaco's JSON language service (which needs its own worker; the
 * editor runs only the generic one, see `setup.ts`): a small Monarch grammar, comments included
 * so `.jsonc` and `tsconfig.json`-style files read well.
 */
import type * as Monaco from "monaco-editor/editor/editor.api.js";

export const JSON_LANGUAGE = {
    id: "json",
    extensions: [".json", ".jsonc", ".json5", ".jsonl", ".geojson", ".webmanifest", ".har"],
    filenames: [".babelrc", ".eslintrc", ".prettierrc", "composer.lock"],
    aliases: ["JSON", "json"],
};

export const JSON_GRAMMAR: Monaco.languages.IMonarchLanguage = {
    tokenPostfix: ".json",
    tokenizer: {
        root: [
            [/"(?:[^"\\]|\\.)*"(?=\s*:)/, "attribute.name"],
            [/"(?:[^"\\]|\\.)*"/, "string"],
            [/-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/, "number"],
            [/\b(?:true|false|null)\b/, "keyword"],
            [/\/\/.*$/, "comment"],
            [/\/\*/, "comment", "@comment"],
            [/[{}[\],:]/, "delimiter"],
        ],
        comment: [
            [/[^/*]+/, "comment"],
            [/\*\//, "comment", "@pop"],
            [/[/*]/, "comment"],
        ],
    },
};

export function registerJson(monaco: typeof Monaco): void {
    if (monaco.languages.getLanguages().some((l) => l.id === JSON_LANGUAGE.id)) return;
    monaco.languages.register(JSON_LANGUAGE);
    monaco.languages.setMonarchTokensProvider(JSON_LANGUAGE.id, JSON_GRAMMAR);
    monaco.languages.setLanguageConfiguration(JSON_LANGUAGE.id, {
        comments: { lineComment: "//", blockComment: ["/*", "*/"] },
        brackets: [["{", "}"], ["[", "]"]],
        autoClosingPairs: [{ open: "{", close: "}" }, { open: "[", close: "]" }, { open: '"', close: '"', notIn: ["string"] }],
    });
}
