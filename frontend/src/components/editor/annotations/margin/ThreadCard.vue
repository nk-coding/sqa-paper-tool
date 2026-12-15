<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, Pencil, RotateCcw, Trash2 } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { personId, personName } from "@/lib/annotations/display";
import type { Comment, Thread } from "@/lib/annotations/types";
import { formatShortDate } from "@/lib/format";
import AnchorState from "../parts/AnchorState.vue";

/**
 * A comment thread as a margin card. Collapsed: the first comment (clamped) and the number of
 * replies. Expanded (focused): every comment (own ones editable), the anchor state, a reply
 * box (Enter sends, Shift+Enter breaks the line), resolve / reopen.
 */
const props = defineProps<{ thread: Thread; expanded: boolean; canComment: boolean; meId: string | null; busy?: boolean }>();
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
const editing = ref<string | null>(null);
const editText = ref("");

const shown = computed(() => (props.expanded ? props.thread.comments : props.thread.comments.slice(0, 1)));
const more = computed(() => props.thread.comments.length - shown.value.length);
const own = (c: Comment) => !!props.meId && personId(c.author) === props.meId;

function sendReply() {
    if (!reply.value.trim()) return;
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
    <div class="space-y-1.5" :class="thread.resolved_at && 'opacity-70'">
        <div v-for="c in shown" :key="c.id" class="group text-xs">
            <p class="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                <span class="truncate font-medium text-foreground">{{ personName(c.author, c.guest_name) }}</span>
                <span v-if="c.via === 'share_link'" class="shrink-0" data-testid="comment-guest-mark">{{ t("annotations.comments.guest") }}</span>
                <span v-else-if="c.via === 'token'" class="shrink-0">{{ t("annotations.comments.agent") }}</span>
                <span class="shrink-0">{{ formatShortDate(c.created_at, locale) }}</span>
                <span v-if="c.edited_at" class="shrink-0">· {{ t("annotations.comments.edited") }}</span>
                <span v-if="expanded" class="ml-auto flex opacity-0 group-hover:opacity-100 focus-within:opacity-100">
                    <TooltipButton v-if="own(c)" variant="ghost" size="icon-xs" :tooltip="t('annotations.comments.edit')" @click="startEdit(c)"><Pencil /></TooltipButton>
                    <TooltipButton v-if="own(c)" variant="ghost" size="icon-xs" :tooltip="t('annotations.comments.delete')" @click="emit('remove', c.id)"><Trash2 /></TooltipButton>
                </span>
            </p>
            <form v-if="editing === c.id" class="mt-1 space-y-1" @submit.prevent="saveEdit(c)">
                <Textarea v-model="editText" rows="2" class="text-xs md:text-xs" />
                <div class="flex justify-end gap-1">
                    <Button type="button" variant="ghost" size="xs" @click="editing = null">{{ t("annotations.common.cancel") }}</Button>
                    <Button type="submit" size="xs">{{ t("annotations.common.save") }}</Button>
                </div>
            </form>
            <p v-else class="whitespace-pre-wrap" :class="!expanded && 'line-clamp-3'">{{ c.body }}</p>
        </div>
        <p v-if="more > 0" class="text-[11px] text-muted-foreground">{{ t("annotations.comments.replies", { n: more }, more) }}</p>
        <template v-if="expanded">
            <AnchorState :anchor="thread.anchor" :can-fix="canComment" :busy="busy" @reattach="emit('reattach')" @confirm="emit('confirm')" />
            <div v-if="canComment" class="flex items-end gap-1">
                <Textarea
                    v-if="!thread.resolved_at"
                    v-model="reply"
                    rows="1"
                    class="min-h-8 flex-1 py-1 text-xs"
                    :placeholder="t('annotations.comments.reply')"
                    @keydown.enter.exact.prevent="sendReply"
                />
                <TooltipButton v-if="!thread.resolved_at" variant="ghost" size="icon-xs" :disabled="busy" :tooltip="t('annotations.comments.resolve')" @click="emit('resolve')"><Check /></TooltipButton>
                <Button v-else variant="ghost" size="xs" :disabled="busy" @click="emit('reopen')"><RotateCcw />{{ t("annotations.comments.reopen") }}</Button>
            </div>
        </template>
    </div>
</template>
