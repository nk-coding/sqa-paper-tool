/**
 * Completion for `.hyl` editors, answered by the HyLiMo language server: LSP items converted to
 * Monaco's. Registered once per page, by the first diagram that opens; a
 * model that is not an open diagram (or no server running) gets nothing.
 */
import type * as Monaco from "monaco-editor";
import type { CompletionItem, CompletionList, MarkupContent } from "vscode-languageserver-protocol";
import type { MonacoApi } from "../monaco/types";
import { documentUris, toMonacoRange } from "./document";
import { HYLIMO_LANGUAGE } from "./language";
import type { HylimoLanguageServer } from "./languageServer";

type Model = Monaco.editor.ITextModel;

/** LSP `CompletionItemKind` → the Monaco kind's name (both enums name the same things). */
const KINDS: Record<number, keyof typeof Monaco.languages.CompletionItemKind> = {
    2: "Method", 3: "Function", 5: "Field", 6: "Variable", 7: "Class", 10: "Property", 14: "Keyword", 15: "Snippet", 21: "Constant",
};

function documentation(doc: string | MarkupContent | undefined): Monaco.IMarkdownString | string | undefined {
    if (!doc || typeof doc === "string") return doc;
    return { value: doc.value }; // Monaco renders markdown without HTML (supportHtml is off)
}

export function toCompletion(monaco: MonacoApi, model: Model, item: CompletionItem, fallback: Monaco.IRange): Monaco.languages.CompletionItem {
    const edit = item.textEdit;
    const range = edit && "range" in edit ? toMonacoRange(model, edit.range) : edit ? toMonacoRange(model, edit.replace) : fallback;
    const { CompletionItemKind, CompletionItemInsertTextRule } = monaco.languages;
    return {
        label: item.label,
        kind: CompletionItemKind[KINDS[item.kind ?? 0] ?? "Text"],
        detail: item.detail,
        documentation: documentation(item.documentation),
        sortText: item.sortText,
        filterText: item.filterText,
        insertText: edit?.newText ?? item.insertText ?? item.label,
        insertTextRules: item.insertTextFormat === 2 ? CompletionItemInsertTextRule.InsertAsSnippet : undefined,
        range,
    };
}

function wordRange(model: Model, position: Monaco.Position): Monaco.IRange {
    const word = model.getWordUntilPosition(position);
    return { startLineNumber: position.lineNumber, endLineNumber: position.lineNumber, startColumn: word.startColumn, endColumn: word.endColumn };
}

export function registerHylimoProviders(monaco: MonacoApi, server: () => HylimoLanguageServer | undefined): Monaco.IDisposable[] {
    const target = (model: Model) => {
        const uri = documentUris.get(model.uri.toString());
        const s = server();
        return uri && s ? { uri, s } : null;
    };
    return [
        monaco.languages.registerCompletionItemProvider(HYLIMO_LANGUAGE, {
            triggerCharacters: ".(".split(""),
            async provideCompletionItems(model, position) {
                const t = target(model);
                if (!t) return { suggestions: [] };
                const answer = await t.s.request<CompletionItem[] | CompletionList | null>("textDocument/completion", {
                    textDocument: { uri: t.uri }, position: { line: position.lineNumber - 1, character: position.column - 1 },
                });
                const items = Array.isArray(answer) ? answer : answer?.items ?? [];
                const fallback = wordRange(model, position);
                return { suggestions: items.map((i) => toCompletion(monaco, model, i, fallback)) };
            },
        }),
    ];
}
