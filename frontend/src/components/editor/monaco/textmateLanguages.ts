/**
 * The languages Monaco has no grammar for, highlighted with VS Code's TextMate grammars from
 * `@shikijs/langs` (`textmate.ts`). Each grammar is its own chunk, loaded when a file of its language
 * opens. Only grammars under a permissive licence may stand here, the grammars they embed included
 * (docs/develop/licensing.md; Ada, nginx and Racket are GPL, TOML and MATLAB name no licence: the last
 * two are in `ownGrammars.ts`): `languagesMonacoLacksGetSyntaxHighlighting.test.ts` holds the list.
 */
import type { LanguageRegistration } from "@shikijs/primitive";

export interface TextmateLanguage {
    id: string;
    aliases: string[];
    extensions?: string[];
    filenames?: string[];
    /** What starts a line comment (the editor's toggle comment). */
    comment?: string;
    /** The language's grammar among those `grammar` loads, when it is not called `id`. */
    name?: string;
    /** The grammar and those it embeds. */
    grammar: () => Promise<{ default: LanguageRegistration[] }>;
}

export const TEXTMATE_LANGUAGES: TextmateLanguage[] = [
    { id: "asm", aliases: ["Assembly"], extensions: [".asm", ".s"], comment: ";", grammar: () => import("@shikijs/langs/asm") },
    { id: "astro", aliases: ["Astro"], extensions: [".astro"], grammar: () => import("@shikijs/langs/astro") },
    { id: "awk", aliases: ["AWK"], extensions: [".awk"], comment: "#", grammar: () => import("@shikijs/langs/awk") },
    { id: "cmake", aliases: ["CMake"], extensions: [".cmake"], filenames: ["CMakeLists.txt"], comment: "#", grammar: () => import("@shikijs/langs/cmake") },
    { id: "common-lisp", aliases: ["Common Lisp"], extensions: [".lisp", ".lsp", ".asd"], comment: ";", grammar: () => import("@shikijs/langs/common-lisp") },
    { id: "crystal", aliases: ["Crystal"], extensions: [".cr"], comment: "#", grammar: () => import("@shikijs/langs/crystal") },
    { id: "d", aliases: ["D"], extensions: [".d"], comment: "//", grammar: () => import("@shikijs/langs/d") },
    { id: "diff", aliases: ["Diff"], extensions: [".diff", ".patch"], grammar: () => import("@shikijs/langs/diff") },
    { id: "dotenv", aliases: ["dotenv"], extensions: [".env"], filenames: [".env", ".env.example", ".env.local"], comment: "#", grammar: () => import("@shikijs/langs/dotenv") },
    { id: "erlang", aliases: ["Erlang"], extensions: [".erl", ".hrl"], comment: "%", grammar: () => import("@shikijs/langs/erlang") },
    { id: "fish", aliases: ["Fish"], extensions: [".fish"], comment: "#", grammar: () => import("@shikijs/langs/fish") },
    { id: "fortran", name: "fortran-free-form", aliases: ["Fortran"], extensions: [".f90", ".f95", ".f03", ".f08"], comment: "!", grammar: () => import("@shikijs/langs/fortran-free-form") },
    { id: "fortran-fixed", name: "fortran-fixed-form", aliases: ["Fortran (fixed form)"], extensions: [".f", ".for", ".f77"], grammar: () => import("@shikijs/langs/fortran-fixed-form") },
    { id: "gherkin", aliases: ["Gherkin"], extensions: [".feature"], comment: "#", grammar: () => import("@shikijs/langs/gherkin") },
    { id: "gleam", aliases: ["Gleam"], extensions: [".gleam"], comment: "//", grammar: () => import("@shikijs/langs/gleam") },
    { id: "groovy", aliases: ["Groovy"], extensions: [".groovy", ".gradle"], filenames: ["Jenkinsfile"], comment: "//", grammar: () => import("@shikijs/langs/groovy") },
    { id: "haskell", aliases: ["Haskell"], extensions: [".hs"], comment: "--", grammar: () => import("@shikijs/langs/haskell") },
    { id: "jsonnet", aliases: ["Jsonnet"], extensions: [".jsonnet", ".libsonnet"], comment: "//", grammar: () => import("@shikijs/langs/jsonnet") },
    { id: "lean", aliases: ["Lean"], extensions: [".lean"], comment: "--", grammar: () => import("@shikijs/langs/lean") },
    { id: "makefile", name: "make", aliases: ["Makefile"], extensions: [".mk", ".mak"], filenames: ["Makefile", "GNUmakefile"], comment: "#", grammar: () => import("@shikijs/langs/make") },
    { id: "mermaid", aliases: ["Mermaid"], extensions: [".mmd", ".mermaid"], comment: "%%", grammar: () => import("@shikijs/langs/mermaid") },
    { id: "nix", aliases: ["Nix"], extensions: [".nix"], comment: "#", grammar: () => import("@shikijs/langs/nix") },
    { id: "nushell", aliases: ["Nushell"], extensions: [".nu"], comment: "#", grammar: () => import("@shikijs/langs/nushell") },
    { id: "prisma", aliases: ["Prisma"], extensions: [".prisma"], comment: "//", grammar: () => import("@shikijs/langs/prisma") },
    { id: "prolog", aliases: ["Prolog"], extensions: [".pro", ".prolog"], comment: "%", grammar: () => import("@shikijs/langs/prolog") },
    { id: "sas", aliases: ["SAS"], extensions: [".sas"], grammar: () => import("@shikijs/langs/sas") },
    { id: "stata", aliases: ["Stata"], extensions: [".do", ".ado"], comment: "//", grammar: () => import("@shikijs/langs/stata") },
    { id: "svelte", aliases: ["Svelte"], extensions: [".svelte"], grammar: () => import("@shikijs/langs/svelte") },
    { id: "vhdl", aliases: ["VHDL"], extensions: [".vhd", ".vhdl"], comment: "--", grammar: () => import("@shikijs/langs/vhdl") },
    { id: "vue", aliases: ["Vue"], extensions: [".vue"], grammar: () => import("@shikijs/langs/vue") },
    { id: "wasm", aliases: ["WebAssembly text"], extensions: [".wat"], comment: ";;", grammar: () => import("@shikijs/langs/wasm") },
    { id: "zig", aliases: ["Zig"], extensions: [".zig", ".zon"], comment: "//", grammar: () => import("@shikijs/langs/zig") },
];
