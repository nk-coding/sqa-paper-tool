/**
 * REST routes of a project's research chat and reports (M4, project-scoped since
 * the reorganisation). Owner: chat.
 * The turn itself is an SSE stream: {@link chatApi.messagesUrl} + `lib/sse.ts`.
 */
import { apiUrl, request } from "@/lib/api";
import type { Chat, ChatDetail, Report } from "@/lib/chatTypes";

const enc = encodeURIComponent;

/** A chat reads all of the project's papers, or only the picked ones. */
export interface ChatScope {
    paper_ids?: string[];
}

/** The project's chats: `/api/projects/{id}/chats…` (docs/REORG.md §4). */
export function chatApi(projectId: string) {
    const base = `/projects/${enc(projectId)}/chats`;
    return {
        list: () => request<Chat[]>(base),
        create: (body: ChatScope & { title?: string; lang?: string }) => request<Chat>(base, { body }),
        get: (id: string) => request<ChatDetail>(`${base}/${enc(id)}`),
        update: (id: string, patch: { title?: string; shared?: boolean }) =>
            request<Chat>(`${base}/${enc(id)}`, { method: "PATCH", body: patch }),
        remove: (id: string) => request<void>(`${base}/${enc(id)}`, { method: "DELETE" }),
        cancel: (id: string) => request<void>(`${base}/${enc(id)}/cancel`, { method: "POST" }),
        /** POST {@link MessageBody} here and read the answer as SSE. */
        messagesUrl: (id: string) => apiUrl(`${base}/${enc(id)}/messages`),
    };
}
export type ChatApi = ReturnType<typeof chatApi>;

/**
 * What the user attached to a turn (chat dock): the open manuscript file with its selected lines,
 * or the open paper with its selected item. The agent reads it as a note before the message.
 */
export interface ChatContext {
    /** Project-relative path of the open file. */
    file?: string;
    /** 1-based, inclusive; `text` is the selected text (empty: just the cursor line). */
    selection?: { start_line: number; end_line: number; text: string };
    paper_id?: string;
    item_key?: string;
}

/** Body of a turn. `answers` (question id → answer) closes an open batch `ask_user`. */
export interface MessageBody {
    message: string;
    lang?: string;
    model?: string;
    thinking?: boolean;
    answers?: Record<string, string | string[] | null>;
    context?: ChatContext;
}

/** `md` (Markdown with links), `bib` (BibTeX of the cited papers), `latex` (zip: .tex + .bib). */
export type ExportFormat = "md" | "bib" | "latex";

/** The project's reports: `/api/projects/{id}/reports…`. */
export function reportApi(projectId: string) {
    const base = `/projects/${enc(projectId)}/reports`;
    return {
        list: () => request<Report[]>(base),
        get: (id: string) => request<Report>(`${base}/${enc(id)}`),
        create: (body: { title: string; markdown?: string; chat_id?: string | null }) => request<Report>(base, { body }),
        update: (id: string, patch: { title?: string; markdown?: string }) =>
            request<Report>(`${base}/${enc(id)}`, { method: "PATCH", body: patch }),
        share: (id: string, body: { user_ids?: string[]; all?: boolean }) =>
            request<Report>(`${base}/${enc(id)}/share`, { body }),
        remove: (id: string) => request<void>(`${base}/${enc(id)}`, { method: "DELETE" }),
        /** Download URL: Markdown (.md), BibTeX (.bib) or LaTeX (.zip with .tex + .bib). */
        exportUrl: (id: string, format: ExportFormat) => apiUrl(`${base}/${enc(id)}/export`, { format }),
    };
}
