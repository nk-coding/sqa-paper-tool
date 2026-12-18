<script setup lang="ts">
import { computed, inject, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Bot, Layers, LoaderCircle, LocateFixed, Plus, Sparkles, Trash2 } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { citeCommand } from "@/lib/annotations/display";
import { verdictText } from "@/lib/annotations/status";
import { isSourceEvidence, type Claim, type Evidence, type EvidenceCandidate, type SourceEvidence } from "@/lib/annotations/types";
import { evidenceAddressOf, evidenceTitle } from "@/lib/sources/evidence";
import SourceEvidenceRow from "@/components/sources/SourceEvidenceRow.vue";
import type { Item, Paper } from "@/types";
import { EDITOR_CTX } from "@/components/editor/context";
import { markerState } from "@/lib/annotations/review";
import { rightsOf } from "@/lib/annotations/roles";
import type { ReviewState } from "@/lib/annotations/types";
import EvidencePicker from "./EvidencePicker.vue";
import ReviewControls from "./ReviewControls.vue";
import ReviewPill from "./ReviewPill.vue";
import EvidenceRow from "./EvidenceRow.vue";
import AnchorOriginNote from "./AnchorOriginNote.vue";
import AnchorState from "./AnchorState.vue";
import QuoteText from "./QuoteText.vue";
import StatusPill from "./StatusPill.vue";
import AssignGroupPopover from "@/components/verify/groups/AssignGroupPopover.vue";
import GroupPill from "@/components/verify/groups/GroupPill.vue";
import { errorText } from "@/lib/api";
import { useGroupsStore } from "@/lib/annotations/groupsStore";
import type { ManualCheck } from "../claimActions";

/**
 * One claim: status, cite keys, the verdict of the last check, its evidence and — after
 * "suggest evidence" — the candidates to pick from. As a row of the claims overview it also
 * shows the file and the quoted passage; as a margin card (`card`) it sits beside its line,
 * so it skips them and shows only a one-line evidence summary until it is `expanded`. A grouped
 * claim shows its validation group as a pill; editors move it to another group ("Move to group").
 * "Check again now" (members) runs the checker at once: "Checking…" while it runs, then the new
 * verdict (the review controls' checker pill and rationale), or why it failed, on the card itself.
 */
const props = defineProps<{
    claim: Claim;
    path?: string;
    active: boolean;
    canEdit: boolean;
    /** Paper search needs a session: guests cannot pick evidence by hand. */
    canPick: boolean;
    busy: boolean;
    candidates?: EvidenceCandidate[] | null;
    card?: boolean;
    expanded?: boolean;
    /** The checker run by hand on this claim, if any. */
    manualCheck?: ManualCheck | null;
}>();
const emit = defineEmits<{
    reveal: [];
    reattach: [];
    confirm: [];
    check: [];
    suggest: [];
    remove: [];
    open: [paperId: string | null, paperRef: string, itemKey: string];
    openSource: [ev: SourceEvidence];
    /** A paper item, or a source span (`paperRef` = its address, `itemKey` empty). */
    addEvidence: [paperRef: string, itemKey: string];
    removeEvidence: [ev: Evidence];
    review: [state: ReviewState, note?: string];
}>();
const { t } = useI18n();
const picking = ref(false);
const ctx = inject(EDITOR_CTX, null);
/** Only people verify: signed-in members from commenter up (share-link guests read the state). */
const canReview = computed(() => !!ctx && !ctx.shareToken && rightsOf(ctx.role.value).comment);
const full = computed(() => !props.card || props.expanded);
/** Why the last check failed: the request (shown until the next try), or the checker's stored error. */
const checkError = computed(() => {
    if (props.manualCheck?.error) return props.manualCheck.error;
    const stored = props.claim.check;
    return stored?.error && !stored.stale ? t("annotations.claims.checkFailed", { error: stored.error }) : null;
});
const summary = computed(() => {
    const ev = props.claim.evidence;
    if (!ev.length) return t("annotations.claims.noEvidence");
    const first = evidenceTitle(ev[0]);
    return t("annotations.claims.evidenceSummary", { n: ev.length, first }, ev.length);
});

const groups = useGroupsStore();
const group = computed(() => groups.byId(props.claim.group_id));
const assigning = ref(false);
const groupError = ref<string | null>(null);
/** Only signed-in editors (a session: guests read the group). */
const canGroup = computed(() => props.canEdit && props.canPick && !!groups.projectId);

async function moveTo(fn: () => Promise<unknown>) {
    groupError.value = null;
    try {
        await groups.change(() => fn() as Promise<unknown>);
    } catch (err) {
        groupError.value = errorText(err);
    }
}
const assignTo = (groupId: string | null) => moveTo(() => groups.api().assign([props.claim.id], groupId));
const createAndAssign = (name: string) =>
    moveTo(async () => groups.api().assign([props.claim.id], (await groups.api().create(name)).id));

function picked(paper: Paper, item: Item) {
    picking.value = false;
    emit("addEvidence", paper.ref, item.key);
}
function attached(address: string) {
    picking.value = false;
    emit("addEvidence", address, "");
}
</script>

<template>
    <component :is="card ? 'div' : 'li'" :data-annot-row="claim.id" class="space-y-1.5" :class="[!card && 'px-3 py-2', !card && active && 'bg-accent/60', busy && 'opacity-60']">
        <div class="flex items-center gap-1.5">
            <StatusPill :status="claim.status" />
            <ReviewPill v-if="!full && claim.review" :state="markerState(claim)" compact />
            <!-- The group's name goes first; the cite command takes what is left (the open card shows it whole). -->
            <GroupPill v-if="group && !full" class="min-w-16" :name="group.name" />
            <span v-if="claim.cite_keys.length" class="min-w-0 truncate font-mono text-[11px] text-muted-foreground" :class="group && !full && 'flex-1 basis-0'">{{ citeCommand(claim.cite_keys) }}</span>
            <span v-if="full" class="ml-auto flex shrink-0">
                <TooltipButton v-if="!card" variant="ghost" size="icon-xs" :tooltip="t('annotations.claims.jump')" @click="emit('reveal')"><LocateFixed /></TooltipButton>
                <TooltipButton v-if="canReview" variant="ghost" size="icon-xs" :disabled="busy || manualCheck?.running" :tooltip="t('annotations.claims.checkNow')" data-claim-check @click="emit('check')"><Bot /></TooltipButton>
                <TooltipButton v-if="canEdit" variant="ghost" size="icon-xs" :disabled="busy" :tooltip="t('annotations.claims.suggest')" @click="emit('suggest')"><Sparkles /></TooltipButton>
                <TooltipButton v-if="canEdit && canPick" variant="ghost" size="icon-xs" :tooltip="t('annotations.claims.addManually')" @click="picking = !picking"><Plus /></TooltipButton>
                <AssignGroupPopover v-if="canGroup" v-model:open="assigning" :groups="groups.groups" :current="claim.group_id ?? null" @assign="assignTo" @create="createAndAssign">
                    <TooltipButton variant="ghost" size="icon-xs" :disabled="busy" :tooltip="t('annotations.groups.assign')" data-claim-assign-group><Layers /></TooltipButton>
                </AssignGroupPopover>
                <TooltipButton v-if="canEdit" variant="ghost" size="icon-xs" :tooltip="t('annotations.claims.remove')" @click="emit('remove')"><Trash2 /></TooltipButton>
            </span>
        </div>
        <button v-if="!card" type="button" class="block w-full text-left" @click="emit('reveal')">
            <p class="truncate font-mono text-[11px] text-muted-foreground">{{ path || claim.anchor.path }}</p>
            <QuoteText :text="claim.anchor.quote" />
        </button>
        <p v-if="manualCheck?.running" class="flex items-center gap-1 text-xs text-muted-foreground" role="status" data-claim-checking>
            <LoaderCircle class="size-3 animate-spin" aria-hidden="true" />{{ t("annotations.claims.checking") }}
        </p>
        <p v-else-if="checkError" class="text-xs text-destructive" role="alert" data-claim-check-error>{{ checkError }}</p>
        <p v-if="!full" class="truncate text-xs text-muted-foreground">{{ summary }}</p>
        <template v-else>
            <GroupPill v-if="group" :name="group.name" />
            <p v-if="groupError" class="text-xs text-destructive">{{ groupError }}</p>
            <AnchorOriginNote :anchor="claim.anchor" :item-id="claim.id" />
            <AnchorState :anchor="claim.anchor" :can-fix="canEdit" :busy="busy" @reattach="emit('reattach')" @confirm="emit('confirm')" />
            <ReviewControls v-if="claim.review" :claim="claim" :can-review="canReview" :busy="busy" show-rationale @review="(s, n) => emit('review', s, n)" />
            <p v-if="verdictText(claim.verdict)" class="text-xs"><span class="font-medium">{{ t("annotations.claims.verdict") }}:</span> {{ verdictText(claim.verdict) }}</p>
            <ul v-if="claim.evidence.length" class="divide-y divide-border">
                <template v-for="ev in claim.evidence" :key="evidenceAddressOf(ev)">
                    <SourceEvidenceRow v-if="isSourceEvidence(ev)" :evidence="ev" :can-edit="canEdit" @open="emit('openSource', ev)" @remove="emit('removeEvidence', ev)" />
                    <EvidenceRow
                        v-else
                        mode="evidence"
                        :paper-id="ev.paper_id"
                        :paper-ref="ev.paper_ref"
                        :item-key="ev.item_key"
                        :kind="ev.kind"
                        :text="ev.text"
                        :title="ev.title"
                        :can-edit="canEdit"
                        @open="emit('open', ev.paper_id, ev.paper_ref, ev.item_key)"
                        @remove="emit('removeEvidence', ev)"
                    />
                </template>
            </ul>
            <p v-else class="text-xs text-muted-foreground">{{ t("annotations.claims.noEvidence") }}</p>
            <div v-if="candidates" class="rounded-md bg-panel-header px-2 py-1">
                <p class="text-[11px] font-medium text-muted-foreground">{{ t("annotations.claims.candidates", { n: candidates.length }) }}</p>
                <ul class="divide-y divide-border">
                    <EvidenceRow
                        v-for="c in candidates"
                        :key="c.paper_ref + c.item_key"
                        mode="candidate"
                        :paper-id="c.paper_id"
                        :paper-ref="c.paper_ref"
                        :item-key="c.item_key"
                        :text="c.text"
                        :title="c.title"
                        :score="c.score"
                        :can-edit="canEdit"
                        @open="emit('open', c.paper_id ?? null, c.paper_ref, c.item_key)"
                        @add="emit('addEvidence', c.paper_ref, c.item_key)"
                    />
                </ul>
            </div>
            <EvidencePicker v-if="picking" @pick="picked" @attach="attached" @cancel="picking = false" />
            <Button v-if="!claim.evidence.length && canEdit && !candidates" variant="outline" size="xs" :disabled="busy" @click="emit('suggest')">
                <Sparkles />{{ t("annotations.claims.suggest") }}
            </Button>
        </template>
    </component>
</template>
