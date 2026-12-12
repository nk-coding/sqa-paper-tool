/**
 * The context a chat turn can carry (chat dock): the open manuscript file with its selection, the
 * open paper with its selected item. Pure helpers — the dock turns them into toggleable chips and
 * merges the chips that are on into the `context` of the message (`lib/chatApi.ts` ChatContext;
 * backend `chat/context.py` writes the agent's note from it). Owner: chat.
 */
import type { ChatContext } from "@/lib/chatApi";

/** The selected text is cut here (the backend cuts again at its own limit). */
export const MAX_SELECTION_CHARS = 8000;

/** The part of a Monaco selection these helpers read (Monaco's `Selection` fits). */
export interface SelectionLike {
    startLineNumber: number;
    startColumn: number;
    endLineNumber: number;
    endColumn: number;
    isEmpty(): boolean;
}

/** The part of a Monaco editor these helpers read (`IStandaloneCodeEditor` fits). */
export interface EditorLike {
    getSelection(): SelectionLike | null;
    getModel(): { getValueInRange(range: SelectionLike): string } | null;
}

/**
 * The file and its selected lines. A selection that ends at the start of a line does not count
 * that line (VS Code); an empty selection is the cursor's line with no text.
 */
export function selectionContext(editor: EditorLike | null, path: string | null): ChatContext | null {
    const sel = editor?.getSelection();
    const model = editor?.getModel();
    if (!sel || !model || !path) return null;
    if (sel.isEmpty()) return { file: path, selection: { start_line: sel.startLineNumber, end_line: sel.startLineNumber, text: "" } };
    const endLine = sel.endColumn === 1 && sel.endLineNumber > sel.startLineNumber ? sel.endLineNumber - 1 : sel.endLineNumber;
    const text = model.getValueInRange(sel).slice(0, MAX_SELECTION_CHARS);
    return { file: path, selection: { start_line: sel.startLineNumber, end_line: endLine, text } };
}

/** The open paper (and the item the reader was opened at). */
export function paperContext(paperId: string | null, itemKey?: string | null): ChatContext | null {
    if (!paperId) return null;
    return itemKey ? { paper_id: paperId, item_key: itemKey } : { paper_id: paperId };
}

/** `file` = the editor, `paper` = the reader, `pinned` = handed over by `useChatDock().ask`. */
export type ChipKind = "file" | "paper" | "pinned";

export interface ContextChip {
    kind: ChipKind;
    context: ChatContext;
    on: boolean;
}

/**
 * The context of the message: the chips that are on, merged. A pinned file selection replaces the
 * editor's live one (it is what the user asked about).
 */
export function assembleContext(chips: readonly ContextChip[]): ChatContext | undefined {
    const on = chips.filter((c) => c.on);
    const pinned = on.find((c) => c.kind === "pinned");
    const out: ChatContext = {};
    for (const c of on) {
        if (c.kind === "file" && pinned?.context.file) continue;
        const { file, selection, paper_id, item_key } = c.context;
        if (file) Object.assign(out, { file }, selection ? { selection } : {});
        if (paper_id) Object.assign(out, { paper_id }, item_key ? { item_key } : {});
    }
    return Object.keys(out).length ? out : undefined;
}

/** `intro.tex:3–5` / `intro.tex:7` / `intro.tex` — the file part of a chip. */
export function fileLabel(ctx: ChatContext): string {
    const name = (ctx.file ?? "").split("/").pop() ?? "";
    const sel = ctx.selection;
    if (!sel || !sel.text) return name;
    return sel.start_line === sel.end_line ? `${name}:${sel.start_line}` : `${name}:${sel.start_line}–${sel.end_line}`;
}
