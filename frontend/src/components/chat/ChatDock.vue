<script setup lang="ts">
/**
 * The project chat in the right side panel (VS Code's secondary side bar), beside the manuscript
 * or the related-work reader. Same chat state as the full view (`stores/chat.ts`: one open chat,
 * one stream), so both show the same conversation live. A compact layout: chat picker, turns with
 * folded steps and citation chips, the composer with context chips (open file + selection, open
 * paper + item, a pinned selection from `useChatDock().ask`). A citation opens the cited paper in
 * the related-work reader of the main area; a proposed edit opens the review margin at its card.
 */
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { Maximize2, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { EDITOR_CTX } from "@/components/editor/context";
import { useRightPanel } from "@/components/editor/shell/rightPanel";
import { useRelatedPapers } from "@/components/related/useRelatedPapers";
import { errorText } from "@/lib/api";
import type { ChatContext } from "@/lib/chatApi";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { useChatStore } from "@/stores/chat";
import { useSettingsStore } from "@/stores/settings";
import AskPanel from "./AskPanel.vue";
import ChatComposer from "./ChatComposer.vue";
import DockChatPicker from "./DockChatPicker.vue";
import DockContextChips from "./DockContextChips.vue";
import TurnView from "./TurnView.vue";
import { assembleContext, type ChipKind, type ContextChip } from "./context";
import { focusSource } from "./openSource";
import { useOpenSuggestion } from "./suggestions";
import { useChatDock } from "./useChatDock";
import { useDockContext } from "./useDockContext";

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const chat = useChatStore();
const settings = useSettingsStore();
const { ctx: related, store: papers } = useRelatedPapers();
const live = useDockContext();
const dock = useChatDock();
const openSuggestion = useOpenSuggestion();
const editorCtx = inject(EDITOR_CTX, null);
const rightPanel = useRightPanel();

const scroller = ref<HTMLElement | null>(null);
const composer = ref<InstanceType<typeof ChatComposer> | null>(null);
const notice = ref<string | null>(null);
const pinned = shallowRef<ChatContext | null>(null);
const off = ref<Set<ChipKind>>(new Set());
const onChatRoute = computed(() => route.name === "project-chat");
/** The papers `#` can name: the chat's picked papers, or all of the project's. */
const scopePapers = computed(() => {
    const ids = chat.current?.paper_ids ?? [];
    return ids.length ? papers.papers.filter((p) => ids.includes(p.id)) : papers.papers;
});

const chips = computed<ContextChip[]>(() => {
    const out: ContextChip[] = [];
    if (pinned.value) out.push({ kind: "pinned", context: pinned.value, on: true });
    if (live.editor.value && !pinned.value?.file) out.push({ kind: "file", context: live.editor.value, on: !off.value.has("file") });
    if (live.paper.value) out.push({ kind: "paper", context: live.paper.value, on: !off.value.has("paper") });
    return out;
});

function toggle(kind: ChipKind) {
    const next = new Set(off.value);
    if (!next.delete(kind)) next.add(kind);
    off.value = next;
}

async function load() {
    const pid = related.projectId.value;
    if (!pid || related.guest) return;
    chat.useProject(pid);
    await chat.loadList();
    if (!chat.current && !chat.loading && chat.chats[0]) await chat.open(chat.chats[0].id);
    scrollDown(true);
}
watch(related.projectId, load);

/** Open chat `id` here; the full view, when it is on screen, follows by its route. */
async function pick(id: string) {
    await chat.open(id);
    if (onChatRoute.value) await router.push(related.to("chat", { chatId: id }));
    scrollDown(true);
}

async function create(): Promise<boolean> {
    try {
        const c = await chat.create({ lang: settings.language });
        await pick(c.id);
        return true;
    } catch (err) {
        notice.value = errorText(err);
        return false;
    }
}

async function send(text: string, answers?: Record<string, string | string[] | null>) {
    if (!chat.current && !(await create())) return;
    const context = answers ? undefined : assembleContext(chips.value);
    pinned.value = null;
    scrollDown(true);
    await chat.send(text, { lang: settings.language, ...(answers ? { answers } : {}), ...(context ? { context } : {}) });
}

function openCite(no: number) {
    const src = chat.sourceByNo.get(no);
    const paperId = src ? focusSource(src) : null;
    if (!paperId) return;
    notice.value = papers.byId(paperId) ? null : t("chat.notInProject");
    if (!notice.value) void router.push(related.to("paper", { paperId }));
}

function openFull() {
    void router.push(related.to("chat", chat.current ? { chatId: chat.current.id } : {}));
}

function scrollDown(force = false) {
    void nextTick(() => {
        const el = scroller.value;
        if (el && (force || el.scrollHeight - el.scrollTop - el.clientHeight < 160)) el.scrollTop = el.scrollHeight;
    });
}
watch(() => chat.turns[chat.turns.length - 1]?.answer, () => scrollDown());

/** A request from `useChatDock().ask`: its text into the composer, its context pinned. */
function takeRequest() {
    const req = dock.take();
    if (!req) return;
    pinned.value = req.context;
    void composer.value?.setText(req.text);
}
watch(dock.request, (r) => r && takeRequest());

let detach: (() => void) | null = null;
onMounted(() => {
    void load();
    takeRequest();
    // The proposed edits' ids come from the project's suggestions (shared with the review margin).
    if (editorCtx && !related.guest) detach = useAnnotationsStore().attach(editorCtx);
});
onBeforeUnmount(() => detach?.());
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-chat-dock>
        <div class="flex h-10 shrink-0 items-center gap-1 bg-panel-header pr-1 pl-1.5">
            <DockChatPicker :chats="chat.chats" :current="chat.current" @pick="pick" @create="create" />
            <TooltipButton variant="ghost" size="icon-sm" side="bottom" align="end" :tooltip="t('chat.dock.openFull')" data-dock-full @click="openFull">
                <Maximize2 class="size-3.5" />
            </TooltipButton>
            <TooltipButton variant="ghost" size="icon-sm" side="bottom" align="end" :tooltip="t('chat.dock.close')" data-dock-close @click="rightPanel.open.value = false">
                <X class="size-4" />
            </TooltipButton>
        </div>

        <p v-if="related.guest" class="p-4 text-xs text-muted-foreground">{{ t("chat.dock.membersOnly") }}</p>
        <template v-else>
            <p v-if="notice || chat.error" class="px-3 pt-1.5 text-xs text-destructive">{{ notice || chat.error }}</p>
            <div ref="scroller" class="min-h-0 flex-1 overflow-y-auto">
                <div class="space-y-5 px-3 py-3">
                    <p v-if="chat.loading" class="text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
                    <p v-else-if="!chat.turns.length" class="pt-6 text-center text-xs text-muted-foreground">{{ t("chat.dock.empty") }}</p>
                    <TurnView
                        v-for="turn in chat.turns"
                        :key="turn.id + turn.user_text"
                        compact
                        :turn="turn"
                        :sources="chat.sourceByNo"
                        @cite="openCite"
                        @suggestion="openSuggestion"
                    />
                </div>
            </div>
            <div class="shrink-0 space-y-1.5 px-2 pt-1 pb-2">
                <AskPanel v-if="chat.ask && !chat.streaming" :ask="chat.ask" :busy="chat.streaming" @answer="send" />
                <DockContextChips :chips="chips" @toggle="toggle" @unpin="pinned = null" />
                <ChatComposer
                    ref="composer"
                    compact
                    :papers="scopePapers"
                    :busy="chat.streaming"
                    @send="send"
                    @stop="chat.stop()"
                    @focus="live.refresh()"
                />
            </div>
        </template>
    </div>
</template>
