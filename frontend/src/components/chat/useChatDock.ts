/**
 * "Ask the agent about this": anything in the project (the editor's selection menu, the reader)
 * hands text and context to the chat dock in the right side panel. Owner: chat.
 *
 *     const dock = useChatDock();             // in setup, or anywhere after the shell mounted
 *     dock.ask("", { file: path, selection: { start_line, end_line, text } });
 *
 * `ask` opens the right panel on its chat tab and leaves the request here; the dock (mounted by
 * the panel) takes it: the text goes into its composer, the context becomes a pinned chip.
 * `selectionContext(editor, path)` from `./context` builds the context of a Monaco selection.
 */
import { shallowRef } from "vue";
import { useRightPanel } from "@/components/editor/shell/rightPanel";
import type { ChatContext } from "@/lib/chatApi";

export interface DockRequest {
    text: string;
    context: ChatContext | null;
    nonce: number;
}

const request = shallowRef<DockRequest | null>(null);
let nonce = 0;

export function useChatDock() {
    /** Open the dock and prefill its composer with `text` and the pinned `context`. */
    function ask(text = "", context: ChatContext | null = null): void {
        request.value = { text, context, nonce: ++nonce };
        useRightPanel().show("chat");
    }

    /** The dock's side: the waiting request, once (null when there is none). */
    function take(): DockRequest | null {
        const r = request.value;
        request.value = null;
        return r;
    }

    return { ask, take, request };
}
