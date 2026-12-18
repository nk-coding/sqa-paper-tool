<script setup lang="ts">
/**
 * One item of the Verify queue on a phone (ADR 7 §3, decision 4: verdicts as on the desktop): the
 * **Claim** (the sentence in its source, the people's state and the checker's verdict with its
 * rationale), its **Evidence** (the cited pages, passages highlighted) and the manuscript **PDF** at the
 * sentence (a selection there drafts a comment, claim or suggestion, as on the desktop). Below, the
 * decisions: Verify, Reject (with a note), Skip; "No evidence needed" for an agent's statement. Adding
 * evidence, groups and re-attaching a claim whose sentence is gone stay on the desktop.
 */
import { computed, nextTick, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, ChevronLeft, SkipForward, X } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import Segmented from "@/components/editor/shell/Segmented.vue";
import DraftCard from "@/components/editor/annotations/margin/DraftCard.vue";
import ReviewControls from "@/components/editor/annotations/parts/ReviewControls.vue";
import EvidencePane from "@/components/verify/EvidencePane.vue";
import SentencePane from "@/components/verify/SentencePane.vue";
import type { useVerifyQueue } from "@/components/verify/useVerifyQueue";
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
const openEvidence = (e: Evidence) => (isSourceEvidence(e) ? a.openSource(e) : a.openEvidence(e.paper_id, e.paper_ref, e.item_key));
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-verify-current :data-verify-id="item.id">
        <div class="flex shrink-0 items-center bg-panel-header px-2 py-1">
            <Segmented v-model="tab" :options="TABS" :label="t('mobile.verify.show')" class="w-full [&_button]:flex-auto [&_button]:justify-center" data-verify-tabs />
        </div>
        <div v-if="tab === 'evidence'" class="flex min-h-0 flex-1 flex-col">
            <EvidencePane :item="item" @open="openEvidence" />
        </div>
        <div v-else class="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
            <div v-if="item.type === 'statement'" class="rounded-md bg-accent-amber/10 px-3 py-2 text-sm" data-verify-statement>
                <p class="font-medium">{{ t("annotations.verify.statement") }}</p>
            </div>
            <SentencePane ref="pane" :item="item" :view="tab === 'pdf' ? 'pdf' : 'latex'" :project-id="a.ctx.projectId" @notice="notice" />
            <p v-if="pdfNotice" class="text-xs text-muted-foreground">{{ pdfNotice }}</p>
            <div v-if="pane?.draft" class="rounded-md bg-muted/50 p-2.5" data-verify-draft>
                <DraftCard :draft="pane.draft" :a="a" />
            </div>
            <template v-if="tab === 'claim'">
                <p v-if="claim?.cite_keys.length" class="truncate font-mono text-xs text-muted-foreground">{{ citeCommand(claim.cite_keys) }}</p>
                <ReviewControls v-if="claim" ref="controls" :key="claim.id" :claim="claim" :can-review="false" :busy="q.busy.value" show-rationale @review="(s, n) => q.review(s, n)" />
                <p v-if="claim && !decidable" class="text-xs text-muted-foreground">{{ t("mobile.desktopOnly") }}</p>
            </template>
            <p v-if="q.error.value || a.notice.value" class="text-xs text-destructive">{{ q.error.value || a.notice.value }}</p>
        </div>
        <div class="flex shrink-0 items-center gap-1.5 border-t border-border px-2 py-1.5" data-verify-actions>
            <Button variant="ghost" size="icon" class="size-11" :aria-label="t('annotations.verify.prev')" @click="q.go(-1)"><ChevronLeft /></Button>
            <template v-if="canReview">
                <template v-if="claim && decidable">
                    <Button class="h-11 flex-1" :disabled="q.busy.value" data-verify-action="verify" @click="q.review('verified')"><Check />{{ t("annotations.verification.verify") }}</Button>
                    <Button variant="outline" class="h-11 flex-1" :disabled="q.busy.value" data-verify-action="reject" @click="reject"><X />{{ t("annotations.verification.reject") }}</Button>
                </template>
                <Button v-else-if="!claim" variant="outline" class="h-11 flex-1" :disabled="q.busy.value" data-verify-action="dismiss" @click="q.dismiss()">{{ t("annotations.verify.dismiss") }}</Button>
            </template>
            <Button variant="ghost" class="h-11" :class="!canReview && 'ml-auto'" data-verify-action="skip" @click="q.go(1)"><SkipForward />{{ t("annotations.verify.skip") }}</Button>
        </div>
    </div>
</template>
