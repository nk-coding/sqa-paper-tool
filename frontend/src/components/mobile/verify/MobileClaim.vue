<script setup lang="ts">
/**
 * One item of the Verify queue on a phone (ADR 7 §3, decision 4: verdicts as on the desktop): the
 * **Claim** (the sentence in its source, the people's state and the checker's verdict with its
 * rationale), its **Evidence** (the cited pages, passages highlighted) and the manuscript **PDF** at the
 * sentence (a selection there drafts a comment, claim or suggestion, as on the desktop). Below, the
 * decisions: Verify, Reject (with a note), Skip; "Remove mark" for a passage marked as needing evidence. On
 * the Claim tab members check the claim again now ("Checking…", then the verdict or why it failed) and
 * see the words it was first written about. Adding evidence, groups, deleting and re-attaching a claim
 * whose sentence is gone stay on the desktop. The switch and the
 * decisions are drawn as on the desktop, small (a 28 px switch, 28 px buttons) in 44 px bands; their tap
 * targets stay 44 px (the `.phone` hit area, index.css).
 */
import { computed, nextTick, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Bot, Check, ChevronLeft, SkipForward, X } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import Segmented from "@/components/editor/shell/Segmented.vue";
import DraftCard from "@/components/editor/annotations/margin/DraftCard.vue";
import AnchorOriginNote from "@/components/editor/annotations/parts/AnchorOriginNote.vue";
import CheckStatusLine from "@/components/editor/annotations/parts/CheckStatusLine.vue";
import ReviewControls from "@/components/editor/annotations/parts/ReviewControls.vue";
import EvidencePane from "@/components/verify/EvidencePane.vue";
import MarkDetails from "@/components/verify/MarkDetails.vue";
import CiteLabel from "@/components/common/CiteLabel.vue";
import SentencePane from "@/components/verify/SentencePane.vue";
import { useClaimEdits } from "@/components/verify/useClaimEdits";
import type { useVerifyQueue } from "@/components/verify/useVerifyQueue";
import MobileBand from "../MobileBand.vue";
import { citeCommand } from "@/lib/annotations/display";
import { canDecide } from "@/lib/annotations/review";
import { isSourceEvidence, type Evidence } from "@/lib/annotations/types";

const props = defineProps<{ q: ReturnType<typeof useVerifyQueue>; canReview: boolean }>();
const { t } = useI18n();
const a = props.q.a;
const tab = ref<"claim" | "evidence" | "pdf">("claim");
const TABS = computed(() => [
    { value: "claim" as const, label: t("mobile.verify.claim") },
    { value: "evidence" as const, label: t("annotations.verify.evidence") },
    { value: "pdf" as const, label: t("annotations.verify.view.pdf") },
]);
const item = computed(() => props.q.current.value!);
const claim = computed(() => (item.value.type === "claim" ? item.value : null));
const decidable = computed(() => !!claim.value && canDecide(claim.value));
const edits = useClaimEdits(props.q);
const check = computed(() => (claim.value ? edits.checks.get(claim.value.id) ?? null : null));
const controls = ref<InstanceType<typeof ReviewControls> | null>(null);
const pane = ref<InstanceType<typeof SentencePane> | null>(null);
const pdfNotice = ref<string | null>(null);
function notice(key: string) {
    pdfNotice.value = t(key);
    window.setTimeout(() => (pdfNotice.value = null), 3000);
}
/** Reject asks for a note in the claim's controls (on the Claim tab). */
async function reject() {
    tab.value = "claim";
    await nextTick();
    void controls.value?.startReject();
}
/** The decisions as the desktop draws small buttons: 28 px, 14 px icons (their targets stay 44 px). */
const SMALL = "h-7 px-2.5 [&_svg:not([class*='size-'])]:size-3.5";
const openEvidence = (e: Evidence) => (isSourceEvidence(e) ? a.openSource(e) : a.openEvidence(e.paper_id, e.paper_ref, e.item_key));
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-verify-current :data-verify-id="item.id">
        <MobileBand>
            <Segmented v-model="tab" :options="TABS" :label="t('mobile.verify.show')" data-verify-tabs />
        </MobileBand>
        <div v-if="tab === 'evidence'" class="flex min-h-0 flex-1 flex-col">
            <EvidencePane :item="item" @open="openEvidence" />
        </div>
        <div v-else class="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
            <MarkDetails v-if="item.type === 'statement'" :item="item" class="text-sm" />
            <SentencePane ref="pane" :item="item" :view="tab === 'pdf' ? 'pdf' : 'source'" :project-id="a.ctx.projectId" @notice="notice" />
            <p v-if="pdfNotice" class="text-xs text-muted-foreground">{{ pdfNotice }}</p>
            <div v-if="pane?.draft" class="rounded-md bg-muted/50 p-2.5" data-verify-draft>
                <DraftCard :draft="pane.draft" :a="a" />
            </div>
            <template v-if="tab === 'claim'">
                <p v-if="claim?.cite_keys.length" class="truncate font-mono text-xs text-muted-foreground"><CiteLabel v-for="k in claim.cite_keys" :key="k" :cite-key="k" class="mr-1" />{{ citeCommand(claim.cite_keys) }}</p>
                <ReviewControls v-if="claim" ref="controls" :key="claim.id" :claim="claim" :can-review="false" :can-keep="canReview" :busy="q.busy.value" show-rationale @review="(s, n) => q.review(s, n)" />
                <template v-if="claim">
                    <CheckStatusLine :claim="claim" :manual-check="check" />
                    <Button v-if="canReview && decidable" variant="outline" size="xs" :class="SMALL" :disabled="check?.running" data-verify-check @click="edits.check()"><Bot />{{ t("annotations.verification.checkNow") }}</Button>
                    <AnchorOriginNote :anchor="claim.anchor" :item-id="claim.id" />
                </template>
                <p v-if="claim && !decidable" class="text-xs text-muted-foreground">{{ t("mobile.desktopOnly") }}</p>
            </template>
            <p v-if="q.error.value || a.notice.value" class="text-xs text-destructive">{{ q.error.value || a.notice.value }}</p>
        </div>
        <div class="flex h-11 shrink-0 items-center gap-3 border-t border-border px-2" data-verify-actions>
            <TooltipButton variant="ghost" size="icon-sm" class="size-7" :tooltip="t('annotations.verify.prev')" @click="q.go(-1)"><ChevronLeft /></TooltipButton>
            <template v-if="canReview">
                <template v-if="claim && decidable">
                    <Button size="xs" :class="SMALL" :disabled="q.busy.value" data-verify-action="verify" @click="q.review('verified')"><Check />{{ t("annotations.verification.verify") }}</Button>
                    <Button variant="outline" size="xs" :class="SMALL" :disabled="q.busy.value" data-verify-action="reject" @click="reject"><X />{{ t("annotations.verification.reject") }}</Button>
                </template>
                <Button v-else-if="!claim" variant="outline" size="sm" :disabled="q.busy.value" data-verify-action="remove-mark" @click="q.removeMark()">{{ t("annotations.verify.removeMark") }}</Button>
            </template>
            <Button variant="ghost" size="xs" :class="[SMALL, 'ml-auto']" data-verify-action="skip" @click="q.go(1)"><SkipForward />{{ t("annotations.verify.skip") }}</Button>
        </div>
    </div>
</template>
