/**
 * The project chat's state and actions, shared by the desktop chat workbench (ProjectChatView) and the
 * phone's chat screen (ADR 7 §3): the chats and reports of the project, the open chat (`chatId`, from
 * the route), starting one from its first message, sending, deleting, saving an answer as a report.
 * `opened` runs once a chat is open (the views focus the composer, pick a tab). The views hand in their
 * message scroller and start composer (template refs).
 */
import { computed, nextTick, onMounted, ref, watch, type Ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { useRelatedPapers } from "@/components/related/useRelatedPapers";
import { errorText } from "@/lib/api";
import { reportApi, type ChatScope } from "@/lib/chatApi";
import type { Report, Verdict } from "@/lib/chatTypes";
import { useChatStore } from "@/stores/chat";
import { useSettingsStore } from "@/stores/settings";
import { verdictsByNo } from "./reduce";

/** The start composer gets the text back when starting fails. */
interface Starter {
    setText(text: string): Promise<void> | void;
}

export interface ProjectChatViews {
    scroller: Ref<HTMLElement | null>;
    starter: Ref<Starter | null>;
    opened?: () => void;
    left?: () => void;
}

export function useProjectChat(chatId: Ref<string | null>, views: ProjectChatViews) {
    const { t } = useI18n();
    const route = useRoute();
    const router = useRouter();
    const chat = useChatStore();
    const settings = useSettingsStore();
    const { ctx, store } = useRelatedPapers();
    const starting = ref(false);
    const notice = ref<string | null>(null);
    const reports = ref<Report[]>([]);
    const { scroller, starter } = views;

    async function loadLists() {
        const pid = ctx.projectId.value;
        if (!pid) return;
        chat.useProject(pid);
        await chat.loadList();
        reports.value = await reportApi(pid).list().catch(() => []);
    }
    watch(ctx.projectId, loadLists);
    onMounted(loadLists);

    watch(chatId, async (id) => {
        views.left?.();
        if (ctx.projectId.value) chat.useProject(ctx.projectId.value);
        // `chat` alone shows the chat the dock has open (the same store), else the start composer.
        if (!id && chat.current && !route.query.papers) return void router.replace(ctx.to("chat", { chatId: chat.current.id }));
        if (!id) return chat.reset();
        await chat.open(id);
        views.opened?.();
        scrollDown();
    }, { immediate: true });

    /** The papers `#` can name: the chat's picked papers, or all of the project's. */
    const scopePapers = computed(() => {
        const ids = chat.current?.paper_ids ?? [];
        return ids.length ? store.papers.filter((p) => ids.includes(p.id)) : store.papers;
    });
    const verdicts = computed(() => {
        const all = new Map<number, Verdict>();
        for (const turn of chat.turns) for (const [n, v] of verdictsByNo(turn)) all.set(n, v);
        return all;
    });
    watch(() => chat.turns[chat.turns.length - 1]?.answer, () => scrollDown());

    function scrollDown() {
        void nextTick(() => {
            const el = scroller.value;
            if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 160) el.scrollTop = el.scrollHeight;
        });
    }

    /** The first message: create the chat in `scope`, open it, then send (the text comes back on failure). */
    async function startChat(text: string, scope: ChatScope) {
        starting.value = true;
        notice.value = null;
        try {
            const c = await chat.create({ ...scope, lang: settings.language });
            await chat.open(c.id);
            await router.push(ctx.to("chat", { chatId: c.id }));
        } catch (err) {
            notice.value = errorText(err);
            void starter.value?.setText(text);
            return;
        } finally {
            starting.value = false;
        }
        await send(text);
    }

    /** Back to the start composer (the store forgets the open chat, so `chat` does not reopen it). */
    function newChat() {
        chat.reset();
        void router.push(ctx.to("chat"));
    }

    async function send(text: string, answers?: Record<string, string | string[] | null>) {
        scrollDown();
        await chat.send(text, { lang: settings.language, ...(answers ? { answers } : {}) });
    }

    async function removeChat(id: string) {
        if (!window.confirm(t("chat.list.confirmDelete"))) return;
        await chat.remove(id);
        if (chatId.value === id) await router.push(ctx.to("chat"));
    }

    /** Save the last answer as a report (its sources come along). */
    async function saveReport() {
        const c = chat.current;
        const last = [...chat.turns].reverse().find((x) => x.answer);
        if (!c || !last || !ctx.projectId.value) return;
        try {
            const rep = await reportApi(ctx.projectId.value).create({
                title: c.title || last.user_text.slice(0, 80), markdown: last.answer, chat_id: c.id,
            });
            await router.push(ctx.to("report", { reportId: rep.id }));
        } catch (err) {
            notice.value = errorText(err);
        }
    }

    const scopeLine = computed(() => {
        const ids = chat.current?.paper_ids ?? [];
        return ids.length ? t("chat.scope.ofPapers", ids.length) : t("chat.scope.ofProject", { n: store.papers.length });
    });
    const presetPapers = computed(() => (typeof route.query.papers === "string" ? route.query.papers.split(",") : []));

    return {
        chat, ctx, store, starting, notice, reports, scopePapers, verdicts, scopeLine, presetPapers,
        startChat, newChat, send, removeChat, saveReport,
    };
}
