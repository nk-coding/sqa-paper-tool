// Monaco's Monarch compiler and lexer, imported directly by the grammar test (no typings shipped).
declare module "monaco-editor/editor/standalone/common/monarch/monarchCompile.js" {
    export function compile(languageId: string, json: unknown): unknown;
}
declare module "monaco-editor/editor/standalone/common/monarch/monarchLexer.js" {
    export const MonarchTokenizer: unknown;
}
