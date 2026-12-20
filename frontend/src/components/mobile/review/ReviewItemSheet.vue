<script setup lang="ts">
/**
 * A review item in a sheet (ADR 7 §3): the one place a phone shows a comment thread, a suggestion, a
 * claim — or a draft from a PDF selection. It follows the annotations store like the review margin:
 * the focused item opens it (a tapped mark in the PDF, a row of the Review tab, a notification's deep
 * link, a proposed edit in the chat), a draft opens it; closing it clears the focus (or drops the draft).
 * The body is the margin's card body, expanded (ThreadCard, SuggestionCard, ClaimRow, DraftCard), so
 * features land in both shells. Moving elsewhere (evidence opened in the reader, "Show in the PDF")
 * leaves the sheet but keeps the item focused, so the PDF still marks it.
 *
 * What only the editor can do here (re-attaching a passage, jumping into the source) says so instead.
 */
import { TooltipHint } from "@/components/ui/tooltip";
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { FileText } from "@lucide/vue";
import { Sheet } from "@/components/ui/sheet";
import { useClaimActions } from "@/components/editor/annotations/claimActions";
import DraftCard from "@/components/editor/annotations/margin/DraftCard.vue";
import { groupOf, suggestionHandlers, threadHandlers } from "@/components/editor/annotations/margin/handlers";
import SuggestionCard from "@/components/editor/annotations/margin/SuggestionCard.vue";
import ThreadCard from "@/components/editor/annotations/margin/ThreadCard.vue";
import ClaimRow from "@/components/editor/annotations/parts/ClaimRow.vue";
import QuoteText from "@/components/editor/annotations/parts/QuoteText.vue";
import { useAnnotations } from "@/components/editor/annotations/useAnnotations";
import { useProjectShell } from "@/components/layout/projectShell";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import { useAuthStore } from "@/stores/auth";

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const shell = useProjectShell();
const a = useAnnotations();
const { ctx, store, rights, busy } = a;
const claimActions = useClaimActions(a);
const auth = useAuthStore();
const meId = computed(() => (ctx.shareToken ? null : (auth.me?.id ?? null)));
const notice = ref<string | null>(null);

/** The focused item as a margin entry (null: none, or not loaded yet). */
const entry = computed<MarginEntry | null>(() => {
    const f = store.focus;
    if (!f) return null;
    if (f.kind === "thread") return wrap("thread", store.threads.find((x) => x.id === f.id));
    if (f.kind === "claim") return wrap("claim", store.claims.find((x) => x.id === f.id));
    return wrap("suggestion", store.suggestions.find((x) => x.id === f.id));
});
function wrap<K extends MarginEntry["kind"]>(kind: K, item: Extract<MarginEntry, { kind: K }>["item"] | undefined): MarginEntry | null {
    return item ? ({ key: item.id, kind, item } as MarginEntry) : null;
}

/** The focus the sheet was left for (it stays focused for the PDF's mark, the sheet closed). */
const leftFor = ref<number | null>(null);
const open = computed({
    get: () => !!store.draft || (!!entry.value && store.focus?.nonce !== leftFor.value),
    set: (v: boolean) => {
        if (v) return;
        if (store.draft) store.draft = null;
        else store.clearFocus();
        notice.value = null;
    },
});
/** Leave the sheet without dropping the focus. */
function leave() {
    leftFor.value = store.focus?.nonce ?? null;
}
watch(() => route.path, leave);

const KIND_TITLE = { comment: "mobile.review.newComment", claim: "mobile.review.newClaim", suggest: "mobile.review.newSuggestion", needsEvidence: "mobile.review.newNeedsEvidence" } as const;
const path = computed(() => (entry.value ? a.pathOf(entry.value.item.anchor.file_id) || entry.value.item.anchor.path || "" : ""));
const title = computed(() => {
    if (store.draft) return t(KIND_TITLE[store.draft.kind]);
    if (!entry.value) return "";
    return [t(`mobile.review.kinds.${entry.value.kind}`), path.value].filter(Boolean).join(" · ");
});

/** Desktop-only actions (re-attach a passage, jump into the source) say where they are done. */
const onDesktop = () => (notice.value = t("mobile.desktopOnly"));
const handlersOf = (e: MarginEntry) => {
    if (e.kind === "thread") return { ...threadHandlers(a, e.item), reattach: onDesktop };
    if (e.kind === "suggestion") return { ...suggestionHandlers(a, e.item), reattach: onDesktop };
    return { ...claimActions.handlers(e.item), reattach: onDesktop, reveal: showInPdf, open: openEvidence };
};
function openEvidence(paperId: string | null, ref: string, key: string) {
    leave();
    a.openEvidence(paperId, ref, key);
}

/** The item's passage in the PDF tab: the sheet steps aside, the mark stays. */
function showInPdf() {
    if (!shell) return;
    const home = shell.guest ? { name: "shared", params: { token: shell.shareToken! } } : { name: "project", params: { projectId: ctx.projectId } };
    leave();
    void router.push(home);
}
</script>

<template>
    <Sheet v-model:open="open" :title="title">
        <template v-if="entry && entry.item.anchor.file_id && entry.item.anchor.state !== 'orphaned' && shell?.manuscript.value" #actions>
            <TooltipHint :text="t('mobile.review.showInPdf')" side="bottom">
                <button
                    type="button"
                    class="flex size-11 shrink-0 items-center justify-center rounded-md text-muted-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                    :aria-label="t('mobile.review.showInPdf')"
                    data-show-in-pdf
                    @click="showInPdf"
                ><FileText class="size-5" /></button>
            </TooltipHint>
        </template>
        <div class="space-y-3 px-4 pt-3 pb-4 text-sm" data-review-sheet :data-review-item="entry?.key">
            <p v-if="notice || a.notice.value || store.error" class="text-xs text-destructive">{{ notice || a.notice.value || store.error }}</p>
            <DraftCard v-if="store.draft" :draft="store.draft" :a="a" />
            <template v-else-if="entry">
                <QuoteText v-if="entry.kind === 'thread' && entry.item.anchor.quote" :text="entry.item.anchor.quote" :lines="3" />
                <ThreadCard
                    v-if="entry.kind === 'thread'"
                    :thread="entry.item"
                    expanded
                    :can-comment="rights.comment"
                    :me-id="meId"
                    :busy="busy === entry.key"
                    :focus-reply="false"
                    v-on="handlersOf(entry)"
                />
                <ClaimRow
                    v-else-if="entry.kind === 'claim'"
                    card
                    expanded
                    active
                    :claim="entry.item"
                    :path="path"
                    :can-edit="rights.claim"
                    :can-pick="!ctx.shareToken"
                    :busy="busy === entry.key"
                    :candidates="claimActions.candidates.get(entry.key) ?? null"
                    :manual-check="claimActions.checks.get(entry.key) ?? null"
                    v-on="handlersOf(entry)"
                />
                <SuggestionCard
                    v-else
                    :suggestion="entry.item"
                    expanded
                    :can-decide="rights.decide"
                    :busy="busy === entry.key"
                    :group="groupOf(store.pending, entry.item).length"
                    v-on="handlersOf(entry)"
                />
            </template>
        </div>
    </Sheet>
</template>
