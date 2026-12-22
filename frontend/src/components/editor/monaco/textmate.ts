/**
 * Runs TextMate grammars (`textmateLanguages.ts`) as Monaco tokenizers. Only Shiki's grammar engine is
 * used, not its themes: a token's scopes become one of the names `theme.ts` colours, so these files look
 * like every other. Monaco asks for a tokenizer when a language is first shown (an editor, the diff,
 * `colorize`); engine and grammar load then, each in its own chunk. The engine is Shiki's JavaScript
 * one: no WebAssembly.
 */
import type * as Monaco from "monaco-editor/editor/editor.api.js";
import type { ShikiPrimitive } from "@shikijs/primitive";
import type { StateStack } from "@shikijs/vscode-textmate";
import { TEXTMATE_LANGUAGES, type TextmateLanguage } from "./textmateLanguages";

/** Longer lines (minified code) stay plain, as with Monaco's own grammars. */
const MAX_LINE = 20_000;
/** A line whose patterns take longer keeps what was found so far. */
const LINE_MS = 300;

/** First match wins; the scope is tested from its start. */
const TOKENS: [RegExp, string][] = [
    [/^comment/, "comment"],
    [/^(string|constant\.character)/, "string"],
    [/^constant\.numeric/, "number"],
    [/^constant\.language/, "keyword"],
    [/^constant/, "number"],
    [/^keyword\.operator/, "operator"],
    [/^keyword\.type/, "type"],
    [/^(keyword|storage\.(type\.(function|class|def)|modifier))/, "keyword"],
    [/^storage\.type\.(ts|js|tsx|jsx)$/, "keyword"],
    [/^(storage|entity\.name\.(type|class|namespace)|support\.(type(?!\.property-name)|class))/, "type"],
    [/^(entity\.name\.function|support\.function)/, "entity.name.function"],
    [/^entity\.name\.tag/, "tag"],
    [/^(entity\.other\.attribute-name|support\.type\.property-name|variable\.(other\.)?key)/, "attribute.name"],
    [/^entity/, "variable"],
    [/^variable\.language/, "keyword"],
    [/^invalid/, "invalid"],
    [/^markup\.deleted/, "invalid"],
    [/^markup\.inserted/, "string"],
    [/^(markup\.heading|meta\.diff\.(header|range))/, "keyword"],
    [/^(variable|support)/, ""],
];

/** The theme's token name for a token's scopes (outermost first): the innermost one that says what the
 *  token is. Punctuation belongs to what it delimits (the quotes of a string), else it is a delimiter. */
export function themeToken(scopes: readonly string[]): string {
    for (let i = scopes.length - 1; i > 0; i--) {
        const found = TOKENS.find(([re]) => re.test(scopes[i]));
        if (found) return found[1];
    }
    return scopes.at(-1)?.startsWith("punctuation") ? "delimiter" : "";
}

class TextmateState implements Monaco.languages.IState {
    readonly stack: StateStack | null;
    constructor(stack: StateStack | null) {
        this.stack = stack;
    }
    clone(): TextmateState {
        return new TextmateState(this.stack);
    }
    equals(other: Monaco.languages.IState): boolean {
        if (!(other instanceof TextmateState)) return false;
        return this.stack === other.stack || (!!this.stack && !!other.stack && this.stack.equals(other.stack));
    }
}

let engine: Promise<ShikiPrimitive> | null = null;

function loadEngine(): Promise<ShikiPrimitive> {
    engine ??= Promise.all([import("@shikijs/primitive"), import("@shikijs/engine-javascript")])
        .then(([{ createShikiPrimitive }, { createJavaScriptRegexEngine }]) =>
            createShikiPrimitive({ langs: [], themes: [], engine: createJavaScriptRegexEngine({ forgiving: true }) }))
        .catch((err) => {
            engine = null;
            throw err;
        });
    return engine;
}

/** Monaco's tokenizer of one language, its grammar loaded. */
export async function tokensProvider(lang: TextmateLanguage): Promise<Monaco.languages.TokensProvider> {
    const [shiki, { default: grammars }] = await Promise.all([loadEngine(), lang.grammar()]);
    await shiki.loadLanguage(...grammars);
    const grammar = shiki.getLanguage(lang.name ?? lang.id);
    return {
        getInitialState: () => new TextmateState(null),
        tokenize(line, state) {
            const { stack } = state as TextmateState;
            if (line.length > MAX_LINE) return { tokens: [{ startIndex: 0, scopes: "" }], endState: state };
            let result = grammar.tokenizeLine(line, stack, LINE_MS);
            // A grammar compiles its patterns at their first use, which alone can take that long: once more.
            if (result.stoppedEarly) result = grammar.tokenizeLine(line, stack, LINE_MS);
            const { tokens, ruleStack } = result;
            return { tokens: tokens.map((t) => ({ startIndex: t.startIndex, scopes: themeToken(t.scopes) })), endState: new TextmateState(ruleStack) };
        },
    };
}

export function registerTextmateLanguages(monaco: typeof Monaco): void {
    for (const lang of TEXTMATE_LANGUAGES) {
        monaco.languages.register({ id: lang.id, aliases: lang.aliases, extensions: lang.extensions, filenames: lang.filenames });
        monaco.languages.registerTokensProviderFactory(lang.id, {
            create: () => tokensProvider(lang).catch((err) => {
                console.error(`The ${lang.id} grammar failed to load`, err);
                return null;
            }),
        });
        monaco.languages.setLanguageConfiguration(lang.id, {
            comments: lang.comment ? { lineComment: lang.comment } : undefined,
            brackets: [["{", "}"], ["[", "]"], ["(", ")"]],
            autoClosingPairs: [{ open: "{", close: "}" }, { open: "[", close: "]" }, { open: "(", close: ")" }, { open: '"', close: '"', notIn: ["string", "comment"] }],
        });
    }
}
