<script setup lang="ts">
import { computed, nextTick, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, RotateCcw, X } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { canDecide, checkState, markerState } from "@/lib/annotations/review";
import { personName } from "@/lib/annotations/display";
import { formatShortDate } from "@/lib/format";
import type { Claim, ReviewState } from "@/lib/annotations/types";
import CheckerProposal from "./CheckerProposal.vue";
import CheckCites from "./CheckCites.vue";
import CheckPill from "./CheckPill.vue";
import ProposalList from "./ProposalList.vue";
import ReviewPill from "./ReviewPill.vue";

/**
 * A claim's verification in a card or row: the people's state (who, when, note), the checker's
 * verdict and rationale, and — for people who may review — Verify / Reject (with a note agents
 * read) / back to unverified. `rejecting` can be opened from outside (the R key of the Verify mode).
 * A changed claim says what changed since its review (text, or which evidence); an evidence-only change
 * can be confirmed in one step (same state and note, on the new fingerprint). A partly claim may show the
 * checker's proposed evidence (CheckerProposal: add it or dismiss it).
 */
/** `canKeep`: offer "still verified/rejected" for an evidence-only change where the review buttons
 * live elsewhere (the Verify mode's action bar). */
const props = defineProps<{ claim: Claim; canReview: boolean; canKeep?: boolean; busy?: boolean; showRationale?: boolean }>();
const emit = defineEmits<{ review: [state: ReviewState, note?: string] }>();
const { t, locale } = useI18n();
const rejecting = ref(false);
const note = ref("");
const noteEl = ref<InstanceType<typeof Textarea> | null>(null);
const state = computed(() => markerState(props.claim));
/** The number check's result, shown only while it is current (a stale one spoke of older data). */
const numbers = computed(() => {
    const n = props.claim.check?.numbers;
    return n && !props.claim.check?.stale && (n.missing.length || n.matched.length) ? n : null;
});
const review = computed(() => props.claim.review);
/** Status changed: what moved on since the review; an evidence-only change can be confirmed in one step. */
const changed = computed(() => (review.value?.status === "changed" ? review.value.changed ?? { text: null, evidence: null } : null));
const evidenceOnly = computed(() => changed.value?.text === false && (review.value?.state === "verified" || review.value?.state === "rejected"));
function keep() {
    const r = review.value;
    if (r && (r.state === "verified" || r.state === "rejected")) emit("review", r.state, r.note);
}
const who = computed(() => {
    const r = review.value;
    const o = r?.original;
    if (r?.state === "unverified" && o?.at && (o.state === "verified" || o.state === "rejected")) {
        const key = o.state === "verified" ? "originalVerified" : "originalRejected";
        return t(`annotations.verification.${key}`, { name: personName(o.by) || "?", when: formatShortDate(o.at, locale.value) });
    }
    if (!r?.at || r.state === "unverified") return "";
    return t("annotations.verification.by", { name: personName(r.by) || "?", when: formatShortDate(r.at, locale.value) });
});

async function startReject() {
    note.value = review.value?.note ?? "";
    rejecting.value = true;
    await nextTick();
    (noteEl.value?.$el as HTMLTextAreaElement | undefined)?.focus?.();
}
function confirmReject() {
    emit("review", "rejected", note.value.trim());
    rejecting.value = false;
}
defineExpose({ startReject, confirmReject, rejecting });
</script>

<template>
    <div class="space-y-1.5" data-review-controls>
        <div class="flex flex-wrap items-center gap-1.5">
            <ReviewPill :state="state" />
            <CheckPill :verdict="checkState(claim)" />
            <span v-if="who" class="text-[11px] text-muted-foreground">{{ who }}</span>
            <span v-if="canReview" class="ml-auto flex shrink-0 gap-0.5">
                <template v-if="canDecide(claim)">
                    <TooltipButton variant="ghost" size="icon-xs" :disabled="busy" :tooltip="t('annotations.verification.verify')" data-review="verify" @click="emit('review', 'verified')"><Check /></TooltipButton>
                    <TooltipButton variant="ghost" size="icon-xs" :disabled="busy" :tooltip="t('annotations.verification.reject')" data-review="reject" @click="startReject"><X /></TooltipButton>
                </template>
                <TooltipButton v-if="review && review.state !== 'unverified'" variant="ghost" size="icon-xs" :disabled="busy" :tooltip="t('annotations.verification.reset')" @click="emit('review', 'unverified')"><RotateCcw /></TooltipButton>
            </span>
        </div>
        <div v-if="changed" class="space-y-1 rounded-md bg-muted/60 px-2 py-1 text-xs" data-review-changed>
            <p v-if="changed.text">{{ t("annotations.verification.changedText") }}</p>
            <template v-else-if="changed.text === false">
                <p>{{ t("annotations.verification.changedEvidence") }}</p>
                <ul class="space-y-0.5">
                    <li v-for="e in changed.evidence ?? []" :key="e.address + e.change" class="flex min-w-0 gap-1.5" data-review-change>
                        <span class="shrink-0 text-muted-foreground">{{ t(`annotations.verification.evidenceChange.${e.change}`) }}</span>
                        <span class="truncate font-mono text-[11px]">{{ e.address }}</span>
                    </li>
                </ul>
            </template>
            <p v-else>{{ t("annotations.verification.changedUnknown") }}</p>
            <TooltipButton v-if="(canReview || canKeep) && evidenceOnly && canDecide(claim)" variant="outline" size="xs" :disabled="busy" :tooltip="t('annotations.verification.keepHint')" data-review="keep" @click="keep">
                <Check />{{ t(review?.state === "rejected" ? "annotations.verification.keepRejected" : "annotations.verification.keepVerified") }}
            </TooltipButton>
        </div>
        <p v-if="review?.note && !rejecting" class="rounded-md bg-destructive/5 px-2 py-1 text-xs whitespace-pre-wrap" data-review-note>{{ review.note }}</p>
        <p v-if="showRationale && claim.check?.rationale" class="text-xs text-muted-foreground" :class="claim.check.stale && 'opacity-70'" data-check-rationale>
            <template v-if="claim.check.stale"><span class="font-medium">{{ t("annotations.verification.previousCheck") }}</span>{{ " " }}</template>{{ claim.check.rationale }}
        </p>
        <p v-if="showRationale && claim.check?.checked && !claim.check.stale" class="text-xs text-muted-foreground" data-check-checked>{{ t("annotations.verification.checkedPart", { part: claim.check.checked }) }}</p>
        <p v-if="showRationale && numbers" class="flex flex-wrap gap-x-3 text-xs" data-check-numbers>
            <span v-if="claim.check?.capped_by === 'numbers'" class="w-full text-muted-foreground" data-check-capped>{{ t("annotations.verification.numbersCapped") }}</span>
            <span v-if="numbers.missing.length" class="text-destructive">{{ t("annotations.verification.numbersMissing", { numbers: numbers.missing.join(", ") }) }}</span>
            <span v-if="numbers.matched.length" class="text-muted-foreground">{{ t("annotations.verification.numbersMatched", { numbers: numbers.matched.join(", ") }) }}</span>
        </p>
        <CheckCites v-if="showRationale && claim.check?.cites?.length && !claim.check.stale" :claim="claim" />
        <CheckerProposal v-if="showRationale && claim.check?.proposal" :claim="claim" />
        <ProposalList v-if="showRationale && claim.proposals?.length" :claim="claim" />
        <form v-if="rejecting" class="space-y-1.5" @submit.prevent="confirmReject">
            <label class="block text-[11px] text-muted-foreground">{{ t("annotations.verification.note") }}</label>
            <Textarea ref="noteEl" v-model="note" rows="2" class="min-h-0 text-xs" :placeholder="t('annotations.verification.notePlaceholder')" data-review-note-input
                @keydown.enter.ctrl.prevent="confirmReject" @keydown.esc.stop.prevent="rejecting = false" />
            <div class="flex justify-end gap-1.5">
                <Button type="button" variant="ghost" size="xs" @click="rejecting = false">{{ t("annotations.common.cancel") }}</Button>
                <Button type="submit" variant="destructive" size="xs" :disabled="busy" data-review="confirm-reject">{{ t("annotations.verification.confirmReject") }}</Button>
            </div>
        </form>
    </div>
</template>
