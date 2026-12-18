<script setup lang="ts">
/**
 * The project chat on a phone (ADR 7 §3): one chat across the screen (its turns compact: steps folded,
 * cited sources as chips), the composer at the bottom; the chats, a new chat and the reports behind the
 * top bar's button. A citation opens its evidence sheet; an edit the agent proposed opens in the review
 * item sheet (accept or reject there). Same state and actions as the desktop's (useProjectChat).
 */
import { TooltipHint } from "@/components/ui/tooltip";
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";
import { MessageSquarePlus, MessagesSquare } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import AskPanel from "@/components/chat/AskPanel.vue";
import ChatComposer from "@/components/chat/ChatComposer.vue";
import ChatList from "@/components/chat/ChatList.vue";
import ChatStart from "@/components/chat/ChatStart.vue";
import ReportList from "@/components/chat/ReportList.vue";
import TurnView from "@/components/chat/TurnView.vue";
import type { SuggestionLink } from "@/components/chat/suggestions";
import { useProjectChat } from "@/components/chat/useProjectChat";
import { useAnnotationsStore } from "@/lib/annotations/store";
import MobileTopBar from "../MobileTopBar.vue";
import CitationSheet from "./CitationSheet.vue";

const { t } = useI18n();
const route = useRoute();
const annotations = useAnnotationsStore();
const chatId = computed(() => (typeof route.params.chatId === "string" && route.params.chatId) || null);
const scroller = ref<HTMLElement | null>(null);
const starter = ref<InstanceType<typeof ChatStart> | null>(null);
const listOpen = ref(false);
const {
    chat, store, starting, notice, reports, scopePapers, verdicts, scopeLine, presetPapers,
    startChat, newChat, send, removeChat,
} = useProjectChat(chatId, { scroller, starter, left: () => (listOpen.value = false) });

const cited = ref<number | null>(null);
const citedOpen = computed({ get: () => cited.value !== null, set: (on: boolean) => void (on || (cited.value = null)) });
const source = computed(() => (cited.value === null ? null : chat.sourceByNo.get(cited.value) ?? null));

/** A proposed edit: its card in the item sheet over the chat (the Review tab lists it too). */
function openSuggestion(link: SuggestionLink) {
    if (link.id) annotations.focusItem("suggestion", link.id, false);
}
function startNew() {
    listOpen.value = false;
    newChat();
}
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-mobile-screen="chat">
        <MobileTopBar :title="chat.current?.title || t('chat.title')" :subtitle="chat.current ? scopeLine : ''">
            <template #action>
                <TooltipHint :text="t('mobile.chat.chats')" side="bottom">
                    <button type="button" class="flex size-11 shrink-0 items-center justify-center rounded-md" :aria-label="t('mobile.chat.chats')" data-mobile-chats @click="listOpen = true">
                        <MessagesSquare class="size-5" />
                    </button>
                </TooltipHint>
            </template>
        </MobileTopBar>
        <div class="sheet mx-1.5 mb-1.5 flex min-h-0 flex-1 flex-col overflow-hidden">
            <p v-if="notice || chat.error" class="px-3 pt-2 text-xs text-destructive">{{ notice || chat.error }}</p>
            <template v-if="chatId">
                <div ref="scroller" class="min-h-0 flex-1 overflow-y-auto">
                    <div class="space-y-5 px-3 py-3">
                        <p v-if="chat.loading" class="text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
                        <p v-else-if="!chat.turns.length" class="pt-10 text-center text-sm text-muted-foreground">{{ t("chat.emptyChat") }}</p>
                        <TurnView v-for="turn in chat.turns" :key="turn.id + turn.user_text" :turn="turn" :sources="chat.sourceByNo" compact @cite="(no) => (cited = no)" @suggestion="openSuggestion" />
                    </div>
                </div>
                <div class="shrink-0 space-y-2 px-3 pt-1 pb-2">
                    <AskPanel v-if="chat.ask && !chat.streaming" :ask="chat.ask" :busy="chat.streaming" @answer="send" />
                    <ChatComposer :papers="scopePapers" :busy="chat.streaming" :disabled="!chat.current" @send="send" @stop="chat.stop()" />
                </div>
            </template>
            <ChatStart v-else ref="starter" :papers="store.papers" :preset-papers="presetPapers" :busy="starting" @start="startChat" />
        </div>
        <Sheet v-model:open="listOpen" :title="t('mobile.chat.chats')">
            <template #actions>
                <Button variant="outline" class="h-11" data-chat-new @click="startNew"><MessageSquarePlus />{{ t("chat.new") }}</Button>
            </template>
            <ChatList :chats="chat.chats" :active-id="chatId" @remove="removeChat" />
            <template v-if="reports.length">
                <h3 class="bg-panel-header px-4 py-2 text-xs font-medium text-muted-foreground">{{ t("reports.title") }}</h3>
                <ReportList :reports="reports" />
            </template>
        </Sheet>
        <CitationSheet v-model:open="citedOpen" :source="source" :verdict="cited === null ? null : verdicts.get(cited) ?? null" />
    </div>
</template>
