<script setup lang="ts">
/**
 * The card of a comment thread or suggestion under its mark in the manuscript PDF (itemHover.ts): who,
 * when and what, the latest replies or the change, with the way to its row in the Review panel and, for
 * those who may comment, Resolve. What it shows is what the editor's hover shows (hoverCard.ts).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { personName } from "@/lib/annotations/display";
import { commentAuthor, shownComments } from "@/lib/annotations/hoverCard";
import { hoverContext } from "../annotations/editor/hover";
import CommentText from "../annotations/parts/CommentText.vue";
import DiffPreview from "../annotations/parts/DiffPreview.vue";
import type { ItemCardShown } from "./itemHover";
import PdfHoverCard from "./PdfHoverCard.vue";

const props = defineProps<{ card: ItemCardShown | null; canResolve: boolean }>();
const emit = defineEmits<{ open: []; resolve: [threadId: string]; enter: []; leave: [] }>();
const { t } = useI18n();
const ctx = computed(() => hoverContext());
const thread = computed(() => (props.card?.kind === "thread" ? props.card.thread : null));
const suggestion = computed(() => (props.card?.kind === "suggestion" ? props.card.suggestion : null));
const comments = computed(() => (thread.value ? shownComments(thread.value) : null));
const suggestedBy = computed(() => {
    const s = suggestion.value;
    if (!s) return "";
    return s.author_kind === "agent" ? t("annotations.review.agent") : personName(s.author ?? s.created_by) || t("annotations.review.member");
});
</script>

<template>
    <PdfHoverCard :box="card?.box ?? null" :room="260" data-pdf-item-card @enter="emit('enter')" @leave="emit('leave')">
        <template v-if="comments">
            <template v-for="(c, i) in comments.shown" :key="c.id">
                <div class="flex flex-col gap-0.5">
                    <p class="text-muted-foreground"><span class="font-medium text-popover-foreground">{{ commentAuthor(c, ctx) }}</span> · {{ ctx.date(c.created_at) }}</p>
                    <CommentText :body="c.body" :mentions="c.mentions" class="line-clamp-6 break-words" />
                </div>
                <p v-if="i === 0 && comments.hidden" class="text-muted-foreground">{{ t("annotations.comments.replies", { n: comments.hidden }, comments.hidden) }}</p>
            </template>
        </template>
        <template v-else-if="suggestion">
            <p class="text-muted-foreground">
                <span class="font-medium text-popover-foreground">{{ suggestedBy }}</span> · {{ ctx.date(suggestion.created_at) }} · {{ t("annotations.hoverCard.suggestion") }}
            </p>
            <p v-if="suggestion.replacement_withheld" class="text-muted-foreground">{{ t("annotations.review.withheld") }}</p>
            <DiffPreview v-else :before="suggestion.anchor.quote" :after="suggestion.replacement" />
            <p v-if="suggestion.rationale" class="line-clamp-6 break-words text-muted-foreground">{{ suggestion.rationale }}</p>
        </template>
        <div class="flex gap-3">
            <Button variant="link" size="xs" class="h-auto p-0" @click="emit('open')">{{ t("annotations.hoverCard.open") }}</Button>
            <Button v-if="thread && canResolve && !thread.resolved_at" variant="link" size="xs" class="h-auto p-0" @click="emit('resolve', thread.id)">
                {{ t("annotations.comments.resolve") }}
            </Button>
        </div>
    </PdfHoverCard>
</template>
