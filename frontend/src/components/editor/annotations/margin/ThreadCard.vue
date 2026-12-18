<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Check, ChevronDown, ChevronRight, Pencil, RotateCcw, SendHorizontal, Trash2 } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { personId, personName } from "@/lib/annotations/display";
import { foldedThreads } from "@/lib/annotations/margin";
import type { Comment, Thread } from "@/lib/annotations/types";
import { formatShortDate } from "@/lib/format";
import AnchorOriginNote from "../parts/AnchorOriginNote.vue";
import AnchorState from "../parts/AnchorState.vue";
import CommentText from "../parts/CommentText.vue";
import MentionTextarea from "../parts/MentionTextarea.vue";

/**
 * A comment thread as a margin card: the first comment with resolve / reopen at the top right,
 * then the replies (shown by default; a toggle folds them away and shows how many there are,
 * remembered per thread for the session). Not focused, every text is clamped. Expanded
 * (focused): own comments editable, the anchor state and a reply box that grows with its text
 * (Enter or the send button sends, Shift+Enter breaks the line). Opening the card puts the cursor
 * into the reply box, unless that would take the focus from somewhere else (a highlight clicked
 * in the editor keeps the cursor in the editor, the margin's previous / next keep theirs). Comment
 * boxes offer the members after `@` (MentionTextarea); resolved mentions show as pills (ADR 6 §2).
 * The mobile shell's thread sheet shows the same card, expanded (ADR 7): its edit and delete actions
 * are always there on a phone (no hover), and `focusReply: false` leaves the keyboard down until the
 * reply box is tapped.
 */
const props = withDefaults(
    defineProps<{ thread: Thread; expanded: boolean; canComment: boolean; meId: string | null; busy?: boolean; focusReply?: boolean }>(),
    { busy: false, focusReply: true },
);
const emit = defineEmits<{
    reattach: [];
    confirm: [];
    reply: [body: string];
    resolve: [];
    reopen: [];
    edit: [cid: string, body: string];
    remove: [cid: string];
}>();
const { t, locale } = useI18n();

const reply = ref("");
const replyBox = ref<InstanceType<typeof MentionTextarea> | null>(null);
const editing = ref<string | null>(null);
const editText = ref("");

const first = computed(() => props.thread.comments.slice(0, 1));
const replies = computed(() => props.thread.comments.slice(1));
const folded = computed(() => foldedThreads.has(props.thread.id));
const shown = computed(() => (folded.value ? first.value : props.thread.comments));
const own = (c: Comment) => !!props.meId && personId(c.author) === props.meId;

/** Whether focusing the reply box would take the focus from nothing but the page or this card. */
function focusIsFree(box: HTMLElement): boolean {
    const active = document.activeElement;
    return !active || active === document.body || !!box.closest("[data-margin-card]")?.contains(active);
}
watch(
    () => props.expanded,
    async (open) => {
        if (!open || !props.focusReply || !props.canComment || props.thread.resolved_at) return;
        await nextTick();
        const box = replyBox.value?.textarea();
        if (box instanceof HTMLTextAreaElement && focusIsFree(box)) box.focus({ preventScroll: true });
    },
    { immediate: true },
);

function toggleReplies() {
    if (folded.value) foldedThreads.delete(props.thread.id);
    else foldedThreads.add(props.thread.id);
}
function sendReply() {
    if (!reply.value.trim() || props.busy) return;
    emit("reply", reply.value.trim());
    reply.value = "";
}
function startEdit(c: Comment) {
    editing.value = c.id;
    editText.value = c.body;
}
function saveEdit(c: Comment) {
    if (editText.value.trim() && editText.value !== c.body) emit("edit", c.id, editText.value.trim());
    editing.value = null;
}
</script>

<template>
    <div class="group/thread space-y-1.5" :class="thread.resolved_at && 'opacity-70'">
        <template v-for="(c, i) in shown" :key="c.id">
            <div class="group text-xs" :class="i > 0 && 'border-t border-border/60 pt-1.5'" :data-thread-comment="i === 0 ? 'first' : 'reply'">
                <p class="flex min-h-6 items-center gap-1.5 text-[11px] text-muted-foreground">
                    <span class="truncate font-medium text-foreground">{{ personName(c.author, c.guest_name) }}</span>
                    <span v-if="c.via === 'share_link'" class="shrink-0" data-testid="comment-guest-mark">{{ t("annotations.comments.guest") }}</span>
                    <span v-else-if="c.via === 'token'" class="shrink-0">{{ t("annotations.comments.agent") }}</span>
                    <span class="shrink-0">{{ formatShortDate(c.created_at, locale) }}</span>
                    <span v-if="c.edited_at" class="shrink-0">· {{ t("annotations.comments.edited") }}</span>
                    <span class="ml-auto flex shrink-0 items-center phone:gap-5">
                        <span v-if="expanded" class="flex opacity-0 group-hover:opacity-100 focus-within:opacity-100 phone:gap-5 phone:opacity-100">
                            <TooltipButton v-if="own(c)" variant="ghost" size="icon-xs" :tooltip="t('annotations.comments.edit')" @click.stop="startEdit(c)"><Pencil /></TooltipButton>
                            <TooltipButton v-if="own(c)" variant="ghost" size="icon-xs" :tooltip="t('annotations.comments.delete')" @click.stop="emit('remove', c.id)"><Trash2 /></TooltipButton>
                        </span>
                        <template v-if="i === 0 && canComment">
                            <TooltipButton
                                v-if="!thread.resolved_at"
                                variant="ghost"
                                size="icon-xs"
                                data-testid="thread-resolve"
                                :class="!expanded && 'opacity-0 group-hover/thread:opacity-100 focus-visible:opacity-100'"
                                :disabled="busy"
                                :tooltip="t('annotations.comments.resolve')"
                                @click.stop="emit('resolve')"
                            ><Check /></TooltipButton>
                            <TooltipButton v-else variant="ghost" size="icon-xs" data-testid="thread-reopen" :disabled="busy" :tooltip="t('annotations.comments.reopen')" @click.stop="emit('reopen')"><RotateCcw /></TooltipButton>
                        </template>
                    </span>
                </p>
                <form v-if="editing === c.id" class="mt-1 space-y-1" @submit.prevent="saveEdit(c)">
                    <MentionTextarea v-model="editText" rows="2" class="resize-none text-xs md:text-xs" />
                    <div class="flex justify-end gap-1">
                        <Button type="button" variant="ghost" size="xs" @click="editing = null">{{ t("annotations.common.cancel") }}</Button>
                        <Button type="submit" size="xs">{{ t("annotations.common.save") }}</Button>
                    </div>
                </form>
                <CommentText v-else :body="c.body" :mentions="c.mentions" :class="!expanded && 'line-clamp-3'" />
            </div>
            <button
                v-if="i === 0 && replies.length"
                type="button"
                class="-ml-1 flex items-center gap-0.5 rounded px-1 text-[11px] text-muted-foreground hover:text-foreground focus-visible:ring-1 focus-visible:ring-ring focus-visible:outline-none"
                data-testid="thread-replies-toggle"
                :aria-expanded="!folded"
                @click.stop="toggleReplies"
            >
                <component :is="folded ? ChevronRight : ChevronDown" class="size-3" />
                {{ folded ? t("annotations.comments.showReplies", { n: replies.length }, replies.length) : t("annotations.comments.hideReplies") }}
            </button>
        </template>
        <template v-if="expanded">
            <AnchorOriginNote :anchor="thread.anchor" :item-id="thread.id" />
            <AnchorState :anchor="thread.anchor" :can-fix="canComment" :busy="busy" @reattach="emit('reattach')" @confirm="emit('confirm')" />
            <div v-if="canComment && !thread.resolved_at" class="flex items-end gap-1">
                <MentionTextarea
                    ref="replyBox"
                    v-model="reply"
                    rows="1"
                    class="min-h-8 resize-none py-1.5 text-xs md:text-xs"
                    :placeholder="t('annotations.comments.reply')"
                    @keydown.enter.exact.prevent="sendReply"
                />
                <TooltipButton
                    variant="ghost"
                    size="icon-sm"
                    data-testid="thread-send-reply"
                    :disabled="busy || !reply.trim()"
                    :tooltip="t('annotations.comments.send')"
                    @click.stop="sendReply"
                ><SendHorizontal /></TooltipButton>
            </div>
        </template>
    </div>
</template>
