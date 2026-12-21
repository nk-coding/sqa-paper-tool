<script setup lang="ts">
/**
 * The current claim's details in the Claims area, below its sentence: group and cite keys (and who
 * linked it), "Checking…" or why the last check failed, an approximate position to confirm (editors),
 * the words it was first written about once they read differently, the people's state with the
 * checker's verdict and rationale, and the evidence "Suggest evidence" found. The review buttons live in
 * the action bar; `startReject` opens the note here (key R).
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import CiteLabel from "@/components/common/CiteLabel.vue";
import AnchorOriginNote from "@/components/editor/annotations/parts/AnchorOriginNote.vue";
import AnchorState from "@/components/editor/annotations/parts/AnchorState.vue";
import CandidateList from "@/components/editor/annotations/parts/CandidateList.vue";
import CheckStatusLine from "@/components/editor/annotations/parts/CheckStatusLine.vue";
import ReviewControls from "@/components/editor/annotations/parts/ReviewControls.vue";
import type { ManualCheck } from "@/components/editor/annotations/claimActions";
import { citeCommand } from "@/lib/annotations/display";
import type { Claim, EvidenceCandidate, ReviewState } from "@/lib/annotations/types";
import GroupPill from "./groups/GroupPill.vue";

defineProps<{
    claim: Claim;
    groupName: string | null;
    /** May confirm an evidence-only change (people who review). */
    canKeep: boolean;
    canEdit: boolean;
    busy: boolean;
    manualCheck?: ManualCheck | null;
    candidates?: EvidenceCandidate[] | null;
}>();
const emit = defineEmits<{
    review: [state: ReviewState, note?: string];
    confirm: [];
    reattach: [];
    open: [paperId: string | null, paperRef: string, itemKey: string];
    add: [paperRef: string, itemKey: string];
}>();
const { t } = useI18n();
const controls = ref<InstanceType<typeof ReviewControls> | null>(null);
defineExpose({ startReject: () => controls.value?.startReject() });
</script>

<template>
    <div class="space-y-3" data-claims-details>
        <p class="flex min-w-0 items-center gap-1.5 font-mono text-[11px] text-muted-foreground">
            <GroupPill :name="groupName" class="font-sans" />
            <CiteLabel v-for="k in claim.cite_keys" :key="k" :cite-key="k" />
            <span v-if="claim.cite_keys.length" class="min-w-0 truncate">{{ citeCommand(claim.cite_keys) }}<template v-if="claim.created_via && claim.created_via !== 'user'"> · {{ t(`annotations.verification.via.${claim.created_via}`) }}</template></span>
        </p>
        <CheckStatusLine :claim="claim" :manual-check="manualCheck" />
        <!-- An orphan is re-attached from the action bar; here the approximate position. -->
        <AnchorState v-if="claim.anchor.state === 'fuzzy'" :anchor="claim.anchor" :can-fix="canEdit" :busy="busy" @confirm="emit('confirm')" @reattach="emit('reattach')" />
        <AnchorOriginNote :anchor="claim.anchor" :item-id="claim.id" />
        <ReviewControls ref="controls" :key="claim.id" :claim="claim" :can-review="false" :can-keep="canKeep" :busy="busy" show-rationale @review="(s, n) => emit('review', s, n)" />
        <CandidateList v-if="candidates" :candidates="candidates" :can-edit="canEdit" @open="(id, r, k) => emit('open', id, r, k)" @add="(r, k) => emit('add', r, k)" />
    </div>
</template>
