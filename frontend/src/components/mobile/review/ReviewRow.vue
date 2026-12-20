<script setup lang="ts">
/**
 * One row of the Review list (ADR 7 §3): kind, file and when; the quoted passage; who said what (a
 * comment's first words, a suggestion's new text, a claim's review state). A tap opens the item's
 * sheet. The kind's colour runs down the row's edge.
 *
 * The desktop Review panel (ADR 11 §2) uses the same row, `dense`: tighter, one line of quote, the
 * file left out inside its file group (`inGroup`), and as the main button of a wider row (`nested`:
 * `data-row-main`, the row element around it carries `data-row` and its hover actions).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import KindIcon from "@/components/editor/annotations/margin/KindIcon.vue";
import ReviewPill from "@/components/editor/annotations/parts/ReviewPill.vue";
import { personName } from "@/lib/annotations/display";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import { markerState } from "@/lib/annotations/review";
import { relativeTime } from "@/lib/notifications/display";

const props = defineProps<{ entry: MarginEntry; path: string; dense?: boolean; inGroup?: boolean; nested?: boolean; current?: boolean }>();
const emit = defineEmits<{ open: [] }>();
const { t, locale } = useI18n();

const EDGE = { thread: "border-l-accent-amber", claim: "border-l-accent-blue", suggestion: "border-l-house-in" } as const;
/** When: a claim carries its last change only. */
const created = computed(() => {
    const it = props.entry.item;
    return "created_at" in it ? it.created_at : it.updated_at;
});
const said = computed(() => {
    const e = props.entry;
    if (e.kind === "thread") {
        const first = e.item.comments[0];
        return first ? { who: personName(first.author, first.guest_name), text: first.body } : null;
    }
    if (e.kind === "suggestion") {
        const who = e.item.author_kind === "agent" ? t("annotations.review.agent") : personName(e.item.author ?? e.item.created_by);
        return { who, text: e.item.replacement_withheld ? t("annotations.review.withheld") : `→ ${e.item.replacement}` };
    }
    return null;
});
</script>

<template>
    <button
        type="button"
        :data-row="nested ? undefined : ''"
        :data-row-main="nested ? '' : undefined"
        class="flex w-full min-w-0 flex-col text-left"
        :class="[
            !nested && 'row-focus',
            dense ? 'gap-0.5 border-l-2 py-1.5 pr-3 pl-2.5' : 'gap-1 border-l-2 px-4 py-3',
            EDGE[entry.kind],
            entry.kind === 'thread' && entry.item.resolved_at && 'opacity-70',
        ]"
        :aria-current="current || undefined"
        :aria-expanded="nested ? !!current : undefined"
        :data-review-row="entry.key"
        :data-kind="entry.kind"
        @click="emit('open')"
    >
        <span class="flex w-full min-w-0 items-center gap-1.5 text-xs text-muted-foreground">
            <KindIcon :kind="entry.kind" />
            <span class="shrink-0 font-medium text-foreground">{{ t(`mobile.review.kinds.${entry.kind}`) }}</span>
            <span v-if="!inGroup" class="min-w-0 truncate">{{ path || t("mobile.review.notInFile") }}</span>
            <span v-if="created" class="ml-auto shrink-0 tabular-nums">{{ relativeTime(created, locale) }}</span>
        </span>
        <span v-if="entry.item.anchor.quote" class="text-muted-foreground italic" :class="dense ? 'line-clamp-1 text-xs' : 'line-clamp-2 text-[13px]'">“{{ entry.item.anchor.quote }}”</span>
        <span v-if="said" class="line-clamp-2" :class="dense ? 'text-xs' : 'text-sm'"><strong class="font-semibold">{{ said.who }}</strong> {{ said.text }}</span>
        <ReviewPill v-else-if="entry.kind === 'claim'" :state="markerState(entry.item)" />
    </button>
</template>
