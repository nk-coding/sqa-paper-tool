import { describe, expect, it, vi } from "vitest";
import { compile } from "monaco-editor/editor/standalone/common/monarch/monarchCompile.js";
import { MonarchTokenizer } from "monaco-editor/editor/standalone/common/monarch/monarchLexer.js";

import { OWN_LANGUAGES } from "./ownGrammars";
import { themeToken, tokensProvider } from "./textmate";
import { TEXTMATE_LANGUAGES } from "./textmateLanguages";
import theme from "./theme.ts?raw";

type Tokens = [text: string, token: string][];

/** Pieces of `text` with their theme token, blanks left out. */
function pieces(text: string, tokenize: (line: string) => { startIndex: number; scopes: string }[]): Tokens {
    return text.split("\n").flatMap((line) => {
        const tokens = tokenize(line);
        return tokens.map((t, i): [string, string] => [line.slice(t.startIndex, tokens[i + 1]?.startIndex).trim(), t.scopes]).filter(([s]) => s);
    });
}

async function textmate(id: string, text: string): Promise<Tokens> {
    const provider = await tokensProvider(TEXTMATE_LANGUAGES.find((l) => l.id === id)!);
    let state = provider.getInitialState();
    return pieces(text, (line) => {
        const { tokens, endState } = provider.tokenize(line, state);
        state = endState;
        return tokens;
    });
}

/** Monaco's own Monarch lexer without an editor (as in the LaTeX grammar's test). */
function monarch(id: string, text: string): Tokens {
    const lexer = compile(id, OWN_LANGUAGES.find((l) => l.id === id)!.grammar as never);
    const Tokenizer = MonarchTokenizer as unknown as new (...args: unknown[]) => {
        getInitialState(): unknown;
        tokenize(line: string, eol: boolean, state: unknown): { tokens: { offset: number; type: string }[]; endState: unknown };
    };
    const config = { getValue: () => 20_000, onDidChangeConfiguration: () => ({ dispose() {} }) };
    const tk = new Tokenizer({ languageIdCodec: { encodeLanguageId: () => 1 } }, {}, id, lexer, config);
    let state = tk.getInitialState();
    return pieces(text, (line) => {
        const r = tk.tokenize(line, true, state);
        state = r.endState;
        return r.tokens.map((t) => ({ startIndex: t.offset, scopes: t.type.replace(`.${id}`, "") }));
    });
}

describe("languages Monaco lacks get syntax highlighting", () => {
    it.each([
        ["haskell", "-- note\nmodule M where\nf x = \"a\" ++ show 12", { comment: "note", keyword: "module", string: "a", number: "12" }],
        ["makefile", "# note\nall: main.o\n\techo $^", { comment: "note", "entity.name.function": "all", keyword: "$^" }],
        ["cmake", "# note\nset(A \"b\")", { comment: "# note", keyword: "set", string: "b" }],
        ["nix", "# note\nlet x = \"a\"; in x", { keyword: "let", "attribute.name": "x", string: "a" }],
        ["groovy", "// note\nclass A { int n = 1 }", { comment: "note", keyword: "class", type: "A", number: "1" }],
        ["vue", "<template><p :id=\"x\">a</p></template>\n<script setup>\nconst n = 1; // note\n</script>", { tag: "template", keyword: "const", number: "1", comment: "note" }],
        ["zig", "// note\npub fn main() void { }", { keyword: "fn", "entity.name.function": "main", type: "void" }],
        ["diff", "@@ -1 +1 @@\n-old\n+new", { invalid: "old", string: "new" }],
        ["dotenv", "# note\nKEY=\"v\"", { "attribute.name": "KEY", string: "v" }],
    ])("%s", async (id, text, expected) => {
        const tokens = await textmate(id, text);
        for (const [token, piece] of Object.entries(expected)) expect(tokens.filter(([s]) => s === piece || s.includes(piece)).map(([, t]) => t), `${piece} in ${JSON.stringify(tokens)}`).toContain(token);
    });

    it("carries a block over lines and leaves an endless line plain", async () => {
        expect(await textmate("groovy", "/* one\ntwo */ def")).toEqual(expect.arrayContaining([["two", "comment"]]));
        const [[, token]] = await textmate("zig", `const a = "${"x".repeat(20_001)}";`);
        expect(token).toBe("");
    });

    it("tries a line again that ran out of time while its grammar compiled", async () => {
        const provider = await tokensProvider(TEXTMATE_LANGUAGES.find((l) => l.id === "zig")!);
        const now = vi.spyOn(Date, "now");
        let calls = 0;
        now.mockImplementation(() => (calls++ === 0 ? 0 : 10_000)); // the first try is over at once
        const { tokens } = provider.tokenize("const a = 1;", provider.getInitialState());
        now.mockRestore();
        expect(tokens[0]).toEqual({ startIndex: 0, scopes: "keyword" });
    });

    it("TOML, MATLAB and OCaml by our own grammars", () => {
        expect(monarch("toml", "[tool.ruff] # note\nline-length = 110\nname = \"a # b\"\nok = true")).toEqual([
            ["[tool.ruff]", "type"], ["# note", "comment"], ["line-length", "attribute.name"], ["=", "delimiter"], ["110", "number"],
            ["name", "attribute.name"], ["=", "delimiter"], ["\"a # b\"", "string"], ["ok", "attribute.name"], ["=", "delimiter"], ["true", "keyword"],
        ]);
        const matlab = monarch("matlab", "function y = f(x) % note\ny = x' * 2; s = 'it''s';\n%{\nall\n%}\nend");
        expect(matlab).toEqual(expect.arrayContaining([["function", "keyword"], ["% note", "comment"], ["'", "operator"], ["'it''s'", "string"], ["all", "comment"], ["end", "keyword"]]));
        const ocaml = monarch("ocaml", "(* a (* b *) c *)\nlet f (x : 'a) = Some \"s\" (* d *)");
        expect(ocaml).toEqual(expect.arrayContaining([["let", "keyword"], ["'a", "type"], ["Some", "type"]]));
        expect(ocaml.filter(([s]) => /^[bcd]$/.test(s)).every(([, t]) => t === "comment")).toBe(true);
    });

    it("every token has a colour in the app's theme", () => {
        const names = [["comment.line"], ["string.quoted"], ["constant.numeric"], ["constant.language"], ["keyword.operator"], ["keyword.control"], ["storage.type.int"],
            ["entity.name.function"], ["entity.name.tag"], ["entity.other.attribute-name"], ["entity.source"], ["invalid.illegal"], ["punctuation.separator"]].map((s) => themeToken(["source.x", ...s]));
        for (const name of names) expect(theme, name).toContain(`{ token: "${name}"`);
        expect(themeToken(["source.x", "string.quoted.double.x", "punctuation.definition.string.begin.x"])).toBe("string");
        expect(themeToken(["source.x", "variable.other.x"])).toBe("");
    });
});

/** Grammars whose licence was read (`tm-grammars`' list, 2026-12-22): MIT, Apache-2.0 or BSD-3-Clause.
 *  A grammar brings those it embeds, so a new language, or an update that embeds more, shows up here:
 *  look its licence up before adding it (docs/develop/licensing.md). */
const LICENCE_CHECKED = `asm astro awk c cmake common-lisp crystal css d diff dotenv erlang fish fortran-fixed-form fortran-free-form gherkin gleam
    groovy haskell html html-derivative javascript json jsonnet lean make markdown markdown-nix markdown-vue mermaid nix nushell postcss prisma prolog
    pug sas shellscript sql stata svelte tsx typescript vhdl vue vue-directives vue-interpolations vue-pug-raw-text vue-sfc-style-variable-injection
    vue-v-pre-html vue-v-pre-pug wasm zig`.split(/\s+/);

it("every language's own grammar loads", async () => {
    for (const lang of TEXTMATE_LANGUAGES) {
        const names = (await lang.grammar()).default.map((g) => g.name);
        expect(names, lang.id).toContain(lang.name ?? lang.id);
        await expect(tokensProvider(lang), lang.id).resolves.toBeTruthy();
    }
});

it("only grammars with a checked permissive licence reach the bundle", async () => {
    const loaded = await Promise.all(TEXTMATE_LANGUAGES.map((l) => l.grammar()));
    expect([...new Set(loaded.flatMap((m) => m.default.map((g) => g.name)))].filter((name) => !LICENCE_CHECKED.includes(name))).toEqual([]);
});
