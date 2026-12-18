<script setup lang="ts">
/**
 * The project's chat workbench (M4): Sources | Chats | Reports beside the chat,
 * plus a reader column for the cited paper. `chat` lists the chats and starts
 * one; `chat/:chatId` opens one. A citation pill or a source row opens the
 * cited paper of the project at the item; the reader's title opens the full
 * reader under Related work. Without a chat the composer is there right away
 * (`ChatStart`); the first message creates the chat and opens it.
 */
import { BarAction, BarItem } from "@/components/layout/bar";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu";
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { FilePlus2, MessageSquarePlus } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import AskPanel from "@/components/chat/AskPanel.vue";
import ChatComposer from "@/components/chat/ChatComposer.vue";
import ChatList from "@/components/chat/ChatList.vue";
import ChatStart from "@/components/chat/ChatStart.vue";
import ReportList from "@/components/chat/ReportList.vue";
import SourcesColumn from "@/components/chat/SourcesColumn.vue";
import TurnView from "@/components/chat/TurnView.vue";
import { verdictsByNo } from "@/components/chat/reduce";
import { useCitedReader } from "@/components/chat/useCitedReader";
import { useOpenSuggestion } from "@/components/chat/suggestions";
import ReaderColumn from "@/components/related/ReaderColumn.vue";
import { useRelatedPapers } from "@/components/related/useRelatedPapers";
import { errorText } from "@/lib/api";
import { reportApi, type ChatScope } from "@/lib/chatApi";
import type { Report, Verdict } from "@/lib/chatTypes";
import { useChatStore } from "@/stores/chat";
import { useSettingsStore } from "@/stores/settings";
import WorkbenchBar from "@/components/editor/shell/WorkbenchBar.vue";

const props = defineProps<{ chatId?: string; projectId?: string }>();
const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const chat = useChatStore();
const settings = useSettingsStore();
const { ctx, store } = useRelatedPapers();
const reader = useCitedReader();
const openSuggestion = useOpenSuggestion();

/** `auto-save-id` of the workbench splitter (reka keeps the sizes). */
const COLUMNS_SAVE_ID = "sqa-papers-chat-columns";

const chatId = computed(() => props.chatId || null);
const leftTab = ref<"sources" | "chats" | "reports">("chats");
const starting = ref(false);
const notice = ref<string | null>(null);
const reports = ref<Report[]>([]);
const scroller = ref<HTMLElement | null>(null);
const composer = ref<InstanceType<typeof ChatComposer> | null>(null);
const starter = ref<InstanceType<typeof ChatStart> | null>(null);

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
    reader.reset();
    if (ctx.projectId.value) chat.useProject(ctx.projectId.value);
    // `chat` alone shows the chat the dock has open (the same store), else the start composer.
    if (!id && chat.current && !route.query.papers) return void router.replace(ctx.to("chat", { chatId: chat.current.id }));
    if (!id) return chat.reset();
    await chat.open(id);
    leftTab.value = chat.sources.length ? "sources" : "chats";
    scrollDown();
    composer.value?.focus();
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

watch(() => chat.sources.length, (n, prev) => {
    if (n && !prev) leftTab.value = "sources";
});
watch(() => chat.turns[chat.turns.length - 1]?.answer, () => scrollDown());

function scrollDown() {
    void nextTick(() => {
        const el = scroller.value;
        if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 160) el.scrollTop = el.scrollHeight;
    });
}

function openCite(no: number) {
    const src = chat.sourceByNo.get(no);
    if (src) reader.openSource(src);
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
</script>

<template>
    <div class="flex h-full min-h-0 w-full flex-col" data-project-chat>
        <WorkbenchBar :chat-toggle="false">
            <BarItem :priority="30" hideable><h1 class="text-sm font-semibold">{{ t("chat.title") }}</h1></BarItem>
            <BarItem v-if="chat.current" :priority="90" :flex="112" class="gap-2">
                <span class="h-4 w-px shrink-0 bg-seam" aria-hidden="true" />
                <div class="min-w-0">
                    <p class="max-w-[36vw] truncate text-sm leading-tight font-medium">{{ chat.current.title || t("chat.list.untitled") }}</p>
                    <p class="truncate text-[11px] leading-tight text-muted-foreground">{{ scopeLine }}</p>
                </div>
            </BarItem>
            <div class="ml-auto flex shrink-0 items-center gap-2">
                <BarAction
                    v-if="chat.current"
                    :icon="FilePlus2"
                    :label="t('chat.saveReport')"
                    class="size-7"
                    :disabled="!chat.turns.some((x) => x.answer) || chat.streaming"
                    @click="saveReport"
                />
                <BarItem v-if="chatId" :priority="60" compact>
                    <template #default="{ compact }">
                        <Button size="sm" variant="outline" class="h-7 text-xs" :aria-label="compact ? t('chat.new') : undefined" data-chat-new @click="newChat">
                            <MessageSquarePlus class="size-3.5" /><template v-if="!compact">{{ t("chat.new") }}</template>
                        </Button>
                    </template>
                    <template #menu><DropdownMenuItem @select="newChat"><MessageSquarePlus />{{ t("chat.new") }}</DropdownMenuItem></template>
                </BarItem>
            </div>
        </WorkbenchBar>

        <p v-if="notice || reader.notice.value || chat.error" class="px-3 pb-1 text-xs text-destructive">{{ notice || reader.notice.value || chat.error }}</p>

        <ResizablePanelGroup direction="horizontal" :auto-save-id="COLUMNS_SAVE_ID" class="min-h-0 flex-1 gap-0">
            <ResizablePanel id="sources" :order="1" :default-size="24" :min-size="14" class="sheet flex min-h-0 flex-col overflow-hidden">
                <Tabs v-model="leftTab" class="flex h-full min-h-0 flex-col gap-0">
                    <div class="flex h-10 shrink-0 items-center bg-panel-header px-2">
                        <TabsList class="h-8">
                            <TabsTrigger value="sources" class="text-xs">{{ t("chat.sources.title", { n: chat.sources.length }) }}</TabsTrigger>
                            <TabsTrigger value="chats" class="text-xs">{{ t("chat.list.title") }}</TabsTrigger>
                            <TabsTrigger value="reports" class="text-xs">{{ t("reports.title") }}</TabsTrigger>
                        </TabsList>
                    </div>
                    <TabsContent value="sources" class="flex min-h-0 flex-1 flex-col">
                        <SourcesColumn :sources="chat.sources" :verdicts="verdicts" :active-no="reader.activeNo.value" @open="reader.openSource" />
                    </TabsContent>
                    <TabsContent value="chats" class="flex min-h-0 flex-1 flex-col">
                        <ChatList :chats="chat.chats" :active-id="chatId" @remove="removeChat" />
                    </TabsContent>
                    <TabsContent value="reports" class="flex min-h-0 flex-1 flex-col">
                        <ReportList :reports="reports" />
                    </TabsContent>
                </Tabs>
            </ResizablePanel>
            <ResizableHandle gap />

            <!-- No default size: reka keeps a panel's default from its mount, so a fixed one here plus the
                 reader's would exceed 100 % once the reader opens; without one it takes the rest. -->
            <ResizablePanel id="chat" :order="2" :min-size="28" class="sheet flex min-h-0 flex-col overflow-hidden">
                <template v-if="chatId">
                    <div ref="scroller" class="min-h-0 flex-1 overflow-y-auto">
                        <div class="mx-auto max-w-3xl space-y-6 px-4 py-4">
                            <p v-if="chat.loading" class="text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
                            <p v-else-if="!chat.turns.length" class="pt-10 text-center text-sm text-muted-foreground">{{ t("chat.emptyChat") }}</p>
                            <TurnView v-for="turn in chat.turns" :key="turn.id + turn.user_text" :turn="turn" :sources="chat.sourceByNo" @cite="openCite" @suggestion="openSuggestion" />
                        </div>
                    </div>
                    <div class="mx-auto w-full max-w-3xl shrink-0 space-y-2 px-4 pt-1 pb-3">
                        <AskPanel v-if="chat.ask && !chat.streaming" :ask="chat.ask" :busy="chat.streaming" @answer="send" />
                        <ChatComposer ref="composer" :papers="scopePapers" :busy="chat.streaming" :disabled="!chat.current" @send="send" @stop="chat.stop()" />
                    </div>
                </template>
                <ChatStart v-else ref="starter" :papers="store.papers" :preset-papers="presetPapers" :busy="starting" @start="startChat" />
            </ResizablePanel>

            <template v-if="reader.readerPaper.value">
                <ResizableHandle gap />
                <ResizablePanel id="reader" :order="3" :default-size="36" :min-size="22" class="sheet flex min-h-0 flex-col overflow-hidden">
                    <ReaderColumn :paper="reader.readerPaper.value" @close="reader.close" />
                </ResizablePanel>
            </template>
        </ResizablePanelGroup>
    </div>
</template>
