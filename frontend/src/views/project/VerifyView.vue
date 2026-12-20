<script setup lang="ts">
/**
 * Verify mode (docs/guide/verifying-claims.md): every link between a sentence of the manuscript and
 * its evidence, one after the other in reading order. Left the queue (filter, progress), in the middle
 * the sentence in its source file (or, switched to "PDF", in the compiled manuscript, remembered per
 * browser; with "Mark all claims" every listed item marked in its state's colour, a click on a mark
 * selecting it: the manuscript's coverage, ADR 9)
 * with the people's state and the checker's verdict, right the evidence
 * with its page and the passage highlighted. Keys: V verify, R reject (+ note), S or → skip, ← back,
 * E open in the editor, A add evidence, D dismiss an unsupported statement, G move to a validation
 * group. Above the queue the group bar (ADR 2 §11): the group switch, "group by group" with header
 * rows (sign off, export), "Groups…"; Ctrl/⌘- and Shift-click select several claims for G.
 */
import { computed, nextTick, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { useEventListener } from "@vueuse/core";
import { Bot, Check, ChevronLeft, ChevronRight, FilePen, Layers, Link2, Plus, SkipForward, X } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { BarItem } from "@/components/layout/bar";
import VerifyFilterSwitch from "@/components/verify/VerifyFilterSwitch.vue";
import Segmented from "@/components/editor/shell/Segmented.vue";
import WorkbenchBar from "@/components/editor/shell/WorkbenchBar.vue";
import EvidencePicker from "@/components/editor/annotations/parts/EvidencePicker.vue";
import DraftCard from "@/components/editor/annotations/margin/DraftCard.vue";
import ReviewControls from "@/components/editor/annotations/parts/ReviewControls.vue";
import { reattachInEditor } from "@/components/editor/annotations/reattachInEditor";
import EvidencePane from "@/components/verify/EvidencePane.vue";
import QueueList from "@/components/verify/QueueList.vue";
import SentencePane from "@/components/verify/SentencePane.vue";
import { useSentenceView } from "@/components/verify/useSentenceMark";
import { useVerifyQueue } from "@/components/verify/useVerifyQueue";
import { queueStart, useVerifyHistory } from "@/components/verify/useVerifyHistory";
import { useVerifyGroups } from "@/components/verify/useVerifyGroups";
import AssignGroupPopover from "@/components/verify/groups/AssignGroupPopover.vue";
import GroupPill from "@/components/verify/groups/GroupPill.vue";
import GroupScopeBar from "@/components/verify/groups/GroupScopeBar.vue";
import GroupsDialog from "@/components/verify/groups/GroupsDialog.vue";
import SignOffDialog from "@/components/verify/groups/SignOffDialog.vue";
import { useValidationGroups } from "@/components/verify/groups/useValidationGroups";
import { useProjectShell } from "@/components/layout/projectShell";
import { citeCommand } from "@/lib/annotations/display";
import { canDecide, keyAction, type VerifyAction } from "@/lib/annotations/review";
import { isSourceEvidence, type Evidence } from "@/lib/annotations/types";
import { splitterSaveId } from "@/lib/writing/prefs";
import { useDeepLink } from "@/lib/notifications/deepLink";
import type { Item, Paper } from "@/types";

defineProps<{ projectId?: string }>();
const { t } = useI18n();
const router = useRouter();
const shell = useProjectShell();
const q = useVerifyQueue(queueStart(useRoute().query));
const { a } = q;
const queueList = ref<InstanceType<typeof QueueList> | null>(null);
useVerifyHistory(q, queueList);
const vg = useValidationGroups(a);
const g = useVerifyGroups(q, vg);
// `?group=` from a notification (ADR 6 §4): the queue shows that group.
useDeepLink(["group"], [() => vg.store.groups], (_key, id) => {
    if (!vg.store.groups.some((x) => x.id === id)) return false;
    q.scope.value = id;
    return true;
});
const picking = ref(false);
const controls = ref<InstanceType<typeof ReviewControls> | null>(null);
const canReview = computed(() => !a.ctx.shareToken && a.rights.value.comment);
const claim = computed(() => (q.current.value?.type === "claim" ? q.current.value : null));
/** A claim whose sentence was deleted is re-attached, not verified or rejected. */
const decidable = computed(() => !!claim.value && canDecide(claim.value));
const sentenceView = useSentenceView();
const sentencePane = ref<InstanceType<typeof SentencePane> | null>(null);
const pdfNotice = ref<string | null>(null);
/** The manuscript PDF is shown: it takes the column's free height, the claim's details a capped strip below. */
const pdfShown = computed(() => !!sentencePane.value?.showPdf);

/** A selection in the manuscript PDF could not be placed in the source: say why, for a moment. */
function notice(key: string) {
    pdfNotice.value = t(key);
    window.setTimeout(() => (pdfNotice.value = null), 3000);
}

/** A comment, claim or suggestion drafted on the PDF: its form opens under the sentence, focused. */
async function drafted() {
    await nextTick();
    const card = document.querySelector<HTMLElement>("[data-verify-draft]");
    card?.scrollIntoView({ block: "nearest" });
    card?.querySelector<HTMLElement>("textarea, input")?.focus();
}
const VIEWS = computed(() => [
    { value: "source" as const, label: t("annotations.verify.view.source") },
    { value: "pdf" as const, label: t("annotations.verify.view.pdf") },
]);
/** The item whose mark is under the pointer in the PDF: its queue row is highlighted. */
const hoveredId = ref<string | null>(null);

/** A claim's mark clicked in the PDF (ADR 9): select its item, as a click on its queue row. */
function markClicked(id: string) {
    picking.value = false;
    g.select(id, "one");
}

/** The item in the editor (navigation.ts: the editor comes into the main area); a claim focused, so the PDF marks it too. */
function openEditor() {
    const item = q.current.value;
    if (!item?.anchor.file_id) return;
    if (item.type === "claim") return a.reveal("claim", item.id, item.anchor);
    a.ctx.openFile(item.anchor.file_id, item.anchor.state === "orphaned" ? undefined : { from: item.anchor.start, to: item.anchor.end }, { pdf: true });
}

function reattach() {
    const c = claim.value;
    if (!c?.anchor.file_id || !shell) return;
    const fix = a.anchorFixes("claim", c.id, c.anchor);
    void reattachInEditor(a.store, a.ctx, c.anchor.file_id, () => router.push(shell.to("files")), fix.reattach);
}

function picked(paper: Paper, item: Item) {
    picking.value = false;
    void q.addEvidence(paper.ref, item.key);
}

const ACTIONS: Record<VerifyAction, () => void> = {
    verify: () => canReview.value && decidable.value && void q.review("verified"),
    reject: () => canReview.value && decidable.value && void controls.value?.startReject(),
    skip: () => q.go(1),
    next: () => q.go(1),
    prev: () => q.go(-1),
    editor: openEditor,
    add: () => canReview.value && (picking.value = true),
    dismiss: () => canReview.value && void q.dismiss(),
    group: () => vg.canManage.value && g.targets.value.length > 0 && (g.assigning.value = true),
};

/** Open a claim of the sign-off dialog's blocking list in the queue (whatever the filter). */
function openClaim(id: string) {
    q.filter.value = "all";
    g.select(id, "one");
}

useEventListener(window, "keydown", (e: KeyboardEvent) => {
    const target = e.target as HTMLElement | null;
    if (target?.closest("input, textarea, select, [contenteditable=true], [role=dialog], [role=menu]")) return;
    const action = keyAction(e);
    if (!action || q.busy.value) return;
    e.preventDefault();
    ACTIONS[action]();
});

const openEvidence = (e: Evidence) => (isSourceEvidence(e) ? a.openSource(e) : a.openEvidence(e.paper_id, e.paper_ref, e.item_key));

function attached(address: string) {
    picking.value = false;
    void q.addEvidence(address, "");
}
</script>

<template>
    <div class="flex h-full min-h-0 w-full flex-col" data-verify-view>
        <WorkbenchBar>
            <BarItem :priority="30" hideable><span class="text-sm font-medium">{{ t("annotations.verify.title") }}</span></BarItem>
            <BarItem v-slot="{ compact }" :priority="80" compact>
                <VerifyFilterSwitch v-model="q.filter.value" :counts="q.counts.value" :compact="compact" />
            </BarItem>
            <BarItem v-slot="{ compact }" :priority="60" compact hideable class="ml-auto gap-2 pl-3" data-verify-progress>
                <span class="text-xs tabular-nums">{{ t("annotations.verify.progress", { done: q.done.value.done, total: q.done.value.total }) }}</span>
                <span v-if="!compact" class="h-1.5 w-24 overflow-hidden rounded-full bg-muted" role="progressbar" :aria-valuenow="q.done.value.pct" aria-valuemin="0" aria-valuemax="100">
                    <span class="block h-full rounded-full bg-house-in" :style="{ width: `${q.done.value.pct}%` }" />
                </span>
            </BarItem>
        </WorkbenchBar>
        <div class="sheet flex min-h-0 flex-1 overflow-hidden">
            <p v-if="q.loading.value" class="p-6 text-sm text-muted-foreground">{{ t("shell.common.loading") }}</p>
            <div v-else-if="!q.queue.value?.items.length" class="flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground">
                <p class="max-w-md">{{ t("annotations.verify.noClaims") }}</p>
            </div>
            <ResizablePanelGroup v-else direction="horizontal" :auto-save-id="splitterSaveId(a.ctx.projectId, 'verify')" class="min-h-0 flex-1">
                <ResizablePanel :default-size="22" :min-size="14" :max-size="40" class="flex min-h-0 flex-col">
                    <GroupScopeBar v-model:scope="q.scope.value" v-model:by-group="g.byGroup.value" :vg="vg" @manage="g.managing.value = true" @export="(f) => vg.exportReport(f, vg.store.byId(q.scope.value))" />
                    <div v-if="g.selected.value.size > 1" class="flex h-7 shrink-0 items-center gap-1 border-b border-border px-3 text-[11px]" data-verify-selection>
                        <span class="tabular-nums">{{ t("annotations.groups.selected", { n: g.selected.value.size }) }}</span>
                        <Button v-if="vg.canManage.value" size="xs" variant="ghost" class="ml-auto" @click="g.assigning.value = true"><Layers />{{ t("annotations.groups.assignKey") }}<kbd class="ml-1 opacity-70">G</kbd></Button>
                        <Button size="xs" variant="ghost" :class="!vg.canManage.value && 'ml-auto'" @click="g.clearSelection()">{{ t("annotations.groups.clearSelection") }}</Button>
                    </div>
                    <QueueList
                        ref="queueList"
                        :items="q.items.value"
                        :rows="g.rows.value"
                        :current-id="q.current.value?.id ?? null"
                        :hovered-id="hoveredId"
                        :selected="g.selected.value"
                        :group-name="g.groupName"
                        :ungrouped="vg.store.ungrouped"
                        :can-export="vg.canExport.value"
                        :can-sign-off="vg.canSignOff.value"
                        @select="(id, mode) => { picking = false; g.select(id, mode) }"
                        @toggle-group="g.toggleGroup"
                        @signoff="(grp) => (g.signing.value = grp.id)"
                        @export="(f, grp) => vg.exportReport(f, grp)"
                    />
                    <p v-if="!q.items.value.length" class="p-3 text-xs text-muted-foreground">{{ t("annotations.verify.empty") }}</p>
                </ResizablePanel>
                <ResizableHandle />
                <ResizablePanel :default-size="38" :min-size="25" class="flex min-h-0 flex-col">
                    <div v-if="q.current.value" class="flex min-h-0 flex-1 flex-col" data-verify-current :data-verify-id="q.current.value.id">
                        <div class="flex h-9 shrink-0 items-center gap-1 bg-panel-header px-2">
                            <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.verify.prev') + ' (←)'" @click="q.go(-1)"><ChevronLeft /></TooltipButton>
                            <span class="text-xs tabular-nums" data-verify-position>{{ t("annotations.verify.position", { n: q.index.value + 1, total: q.items.value.length }) }}</span>
                            <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.verify.next') + ' (→)'" @click="q.go(1)"><ChevronRight /></TooltipButton>
                            <span class="ml-auto flex items-center gap-0.5">
                                <Segmented v-model="sentenceView" size="row" class="mr-1" :options="VIEWS" :label="t('annotations.verify.view.label')" data-verify-view-switch />
                                <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.verify.openEditor') + ' (E)'" @click="openEditor"><FilePen /></TooltipButton>
                                <TooltipButton v-if="claim && canReview" variant="ghost" size="icon-xs" :disabled="q.busy.value" :tooltip="t('annotations.verification.checkNow')" @click="q.checkNow()"><Bot /></TooltipButton>
                            </span>
                        </div>
                        <div class="flex min-h-0 flex-1 flex-col gap-3 p-3" :class="pdfShown ? 'overflow-hidden' : 'overflow-auto'">
                            <!-- Nothing that comes and goes per item stands above the sentence: stepping through the
                                 queue never moves the PDF (the statement note is in the details below). -->
                            <SentencePane
                                ref="sentencePane"
                                :class="pdfShown ? 'min-h-48 flex-1' : 'shrink-0'"
                                :item="q.current.value"
                                :view="sentenceView"
                                :project-id="a.ctx.projectId"
                                :listed="q.items.value"
                                @notice="notice"
                                @drafted="drafted"
                                @item-hover="(id) => (hoveredId = id)"
                                @item-click="markClicked"
                            />
                            <div class="shrink-0 space-y-3" :class="pdfShown && 'max-h-[40%] overflow-auto'" data-verify-details>
                                <div v-if="q.current.value.type === 'statement'" class="rounded-md bg-accent-amber/10 px-3 py-2 text-xs" data-verify-statement>
                                    <p class="font-medium">{{ t("annotations.verify.statement") }}</p>
                                    <p class="mt-0.5 text-muted-foreground">{{ t("annotations.verify.statementHint") }}</p>
                                </div>
                                <div v-if="sentencePane?.draft" class="rounded-md bg-muted/50 p-2.5" data-verify-draft>
                                    <DraftCard :draft="sentencePane.draft" :a="a" />
                                </div>
                                <p v-if="claim" class="flex min-w-0 items-center gap-1.5 font-mono text-[11px] text-muted-foreground">
                                    <GroupPill :name="g.currentGroup.value?.name ?? null" class="font-sans" />
                                    <span v-if="claim.cite_keys.length" class="min-w-0 truncate">{{ citeCommand(claim.cite_keys) }}<template v-if="claim.created_via && claim.created_via !== 'user'"> · {{ t(`annotations.verification.via.${claim.created_via}`) }}</template></span>
                                </p>
                                <ReviewControls v-if="claim" ref="controls" :key="claim.id" :claim="claim" :can-review="false" :can-keep="canReview" :busy="q.busy.value" show-rationale @review="(s, n) => q.review(s, n)" />
                                <EvidencePicker v-if="picking" @pick="picked" @attach="attached" @cancel="picking = false" />
                                <p v-if="q.error.value || a.notice.value || pdfNotice" class="text-xs text-destructive">{{ q.error.value || a.notice.value || pdfNotice }}</p>
                            </div>
                        </div>
                        <div v-if="canReview" class="flex shrink-0 flex-wrap items-center gap-1.5 bg-panel-header px-2 py-1.5" data-verify-actions>
                            <Button v-if="claim && !decidable" size="xs" variant="outline" :disabled="q.busy.value || !a.rights.value.claim" data-verify-action="reattach" @click="reattach()"><Link2 />{{ t("annotations.anchor.reattach") }}</Button>
                            <template v-else-if="claim">
                                <Button size="xs" :disabled="q.busy.value" data-verify-action="verify" @click="ACTIONS.verify()"><Check />{{ t("annotations.verification.verify") }}<kbd class="ml-1 opacity-70">V</kbd></Button>
                                <Button size="xs" variant="outline" :disabled="q.busy.value" data-verify-action="reject" @click="ACTIONS.reject()"><X />{{ t("annotations.verification.reject") }}<kbd class="ml-1 opacity-70">R</kbd></Button>
                            </template>
                            <Button v-else size="xs" variant="outline" :disabled="q.busy.value" data-verify-action="dismiss" @click="ACTIONS.dismiss()">{{ t("annotations.verify.dismiss") }}<kbd class="ml-1 opacity-70">D</kbd></Button>
                            <Button size="xs" variant="ghost" data-verify-action="skip" @click="ACTIONS.skip()"><SkipForward />{{ t("annotations.verify.skip") }}<kbd class="ml-1 opacity-70">S</kbd></Button>
                            <Button size="xs" variant="ghost" data-verify-action="add" @click="ACTIONS.add()"><Plus />{{ t("annotations.verify.addEvidence") }}<kbd class="ml-1 opacity-70">A</kbd></Button>
                            <AssignGroupPopover
                                v-if="vg.canManage.value && (claim || g.selected.value.size)"
                                v-model:open="g.assigning.value"
                                :groups="vg.store.groups"
                                :current="g.selected.value.size > 1 ? null : (claim?.group_id ?? null)"
                                :count="g.targets.value.length"
                                :busy="a.busy.value === 'group'"
                                @assign="g.assign"
                                @create="g.createAndAssign"
                            >
                                <Button size="xs" variant="ghost" data-verify-action="group"><Layers />{{ t("annotations.groups.assignKey") }}<kbd class="ml-1 opacity-70">G</kbd></Button>
                            </AssignGroupPopover>
                        </div>
                        <!-- In the PDF view the buttons' key caps say it: the PDF gets the two lines. -->
                        <p v-if="!pdfShown" class="shrink-0 px-3 py-1 text-[11px] text-muted-foreground">{{ t("annotations.verify.keys") }}</p>
                    </div>
                    <p v-else class="p-6 text-sm text-muted-foreground">{{ t("annotations.verify.empty") }}</p>
                </ResizablePanel>
                <ResizableHandle />
                <ResizablePanel :default-size="40" :min-size="25" class="flex min-h-0 flex-col">
                    <EvidencePane v-if="q.current.value" :item="q.current.value" @open="openEvidence" />
                </ResizablePanel>
            </ResizablePanelGroup>
        </div>
        <GroupsDialog v-model:open="g.managing.value" :vg="vg" />
        <SignOffDialog
            :open="!!g.signing.value"
            :vg="vg"
            :group="g.signingGroup.value"
            :claims="a.store.claims"
            @update:open="(o) => !o && (g.signing.value = null)"
            @open-claim="openClaim"
        />
    </div>
</template>
