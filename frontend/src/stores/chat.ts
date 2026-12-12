/**
 * The research chat (M4) of the open project: its chat list, the open chat,
 * the citation registry and the live turn. Owner: chat.
 *
 * A turn is `POST /api/projects/{pid}/chats/{id}/messages` read as SSE; events are folded by
 * `components/chat/reduce.ts`. The server saves the turn even when the stream
 * is dropped, so a reload shows what was answered.
 */
import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { errorText } from "@/lib/api";
import { chatApi as projectChatApi, type ChatApi, type ChatScope, type MessageBody } from "@/lib/chatApi";
import type { Chat, ChatDetail, ChatSource, Turn } from "@/lib/chatTypes";
import { streamSse } from "@/lib/sse";
import { liveTurn, pendingAsk, reduceTurn, settleActive } from "@/components/chat/reduce";

export const useChatStore = defineStore("chat", () => {
    const projectId = ref<string | null>(null);
    let chatApi: ChatApi = projectChatApi("");
    const chats = ref<Chat[]>([]);
    const current = ref<ChatDetail | null>(null);
    const turns = ref<Turn[]>([]);
    const sources = ref<ChatSource[]>([]);
    const loading = ref(false);
    const error = ref<string | null>(null);
    const streaming = ref(false);
    let abort: AbortController | null = null;

    const sourceByNo = computed(() => new Map(sources.value.map((s) => [s.no, s])));
    const ask = computed(() => pendingAsk(turns.value));

    /** Switch to the chats of `id` (forgets the previous project's list and open chat). */
    function useProject(id: string): void {
        if (projectId.value === id) return;
        reset();
        chats.value = [];
        projectId.value = id;
        chatApi = projectChatApi(id);
    }

    async function loadList(): Promise<void> {
        if (!projectId.value) return;
        try {
            chats.value = await chatApi.list();
        } catch (err) {
            error.value = errorText(err);
        }
    }

    async function open(id: string): Promise<void> {
        if (current.value?.id === id && !error.value) return;
        stop();
        loading.value = true;
        error.value = null;
        try {
            const detail = await chatApi.get(id);
            current.value = detail;
            turns.value = detail.turns ?? [];
            sources.value = detail.sources ?? [];
        } catch (err) {
            error.value = errorText(err);
            current.value = null;
            turns.value = [];
            sources.value = [];
        } finally {
            loading.value = false;
        }
    }

    function reset(): void {
        stop();
        current.value = null;
        turns.value = [];
        sources.value = [];
        error.value = null;
    }

    async function create(scope: ChatScope & { lang?: string }): Promise<Chat> {
        const chat = await chatApi.create(scope);
        chats.value = [chat, ...chats.value.filter((c) => c.id !== chat.id)];
        return chat;
    }

    async function remove(id: string): Promise<void> {
        await chatApi.remove(id);
        chats.value = chats.value.filter((c) => c.id !== id);
        if (current.value?.id === id) reset();
    }

    async function rename(id: string, title: string): Promise<void> {
        const chat = await chatApi.update(id, { title });
        chats.value = chats.value.map((c) => (c.id === id ? { ...c, ...chat } : c));
        if (current.value?.id === id) current.value = { ...current.value, title: chat.title };
    }

    /** Send `message` in the open chat and stream the answer into a new turn. */
    async function send(message: string, opts: Omit<MessageBody, "message"> = {}): Promise<void> {
        const chat = current.value;
        const text = message.trim();
        if (!chat || (!text && !opts.answers) || streaming.value) return;
        turns.value = [...turns.value, liveTurn(text)];
        const index = turns.value.length - 1;
        streaming.value = true;
        abort = new AbortController();
        const apply = (turn: Turn) => {
            const next = turns.value.slice();
            next[index] = turn;
            turns.value = next;
        };
        try {
            await streamSse(
                chatApi.messagesUrl(chat.id),
                { message: text, ...opts },
                (ev) => {
                    const up = reduceTurn(turns.value[index], ev);
                    apply(up.turn);
                    if (up.effect?.type === "sources") sources.value = up.effect.sources;
                },
                abort.signal,
            );
        } catch (err) {
            const turn = turns.value[index];
            const aborted = err instanceof DOMException && err.name === "AbortError";
            apply({
                ...turn,
                status: aborted ? "cancelled" : "error",
                error: aborted ? null : errorText(err),
                steps: settleActive(turn.steps),
            });
        } finally {
            streaming.value = false;
            abort = null;
            void touch(chat.id);
        }
    }

    /** Move the chat to the top of the list and pick up a title the server gave it. */
    async function touch(id: string): Promise<void> {
        try {
            const fresh = await chatApi.get(id);
            chats.value = [fresh, ...chats.value.filter((c) => c.id !== id)];
            if (current.value?.id === id) {
                current.value = { ...current.value, title: fresh.title, updated_at: fresh.updated_at };
                if (fresh.sources?.length) sources.value = fresh.sources;
            }
        } catch {
            /* the list refreshes on the next visit */
        }
    }

    /** Stop the running turn (the server keeps what was answered so far). */
    function stop(): void {
        if (!abort) return;
        const id = current.value?.id;
        abort.abort();
        abort = null;
        if (id) void chatApi.cancel(id).catch(() => undefined);
    }

    return {
        projectId, chats, current, turns, sources, sourceByNo, ask, loading, error, streaming,
        useProject, loadList, open, reset, create, remove, rename, send, stop,
    };
});
