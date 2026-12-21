<script setup lang="ts">
/**
 * The Claims area (docs/guide/verifying-claims.md): every link between a sentence of the manuscript and
 * its evidence, one after the other in reading order. Left the queue under one filter column (the group
 * bar, then the review state, the checker and the file, what narrows shown as chips; QueueFilters); the
 * top bar keeps the title, "Citations without claim" and the progress. In the middle
 * the sentence in its source file (or, switched to "PDF", in the compiled manuscript, remembered per
 * browser; with "Mark all claims" every listed item marked in its state's colour, a click on a mark
 * selecting it: the manuscript's coverage, ADR 9)
 * with the people's state and the checker's verdict, right the evidence
 * with its page and the passage highlighted. Keys: V verify, R reject (+ note), S or → skip, ← back,
 * E open in the editor, A add evidence, D remove a needs-evidence mark, G move to a validation
 * group. Above the queue the group bar (ADR 2 §11): the group switch, "group by group" with header
 * rows (sign off, export), "Groups…"; Ctrl/⌘- and Shift-click select several claims for G.
 * Editors also suggest evidence, remove an evidence item, confirm an approximate position and delete
 * the claim (useClaimEdits); members check it again now. The filter "Citations without claim" lists the
 * `\cite` sites no claim covers, one click makes the claim (CitationSites). Share-link guests read
 * the area: no review, edit or check actions.
 */
import { computed, nextTick, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { useElementSize, useEventListener } from "@vueuse/core";
import { Bot, Check, ChevronLeft, ChevronRight, Ellipsis, FilePen, Layers, Link2, LoaderCircle, Plus, Quote, RotateCcw, SkipForward, Sparkles, Trash2, X } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { TooltipHint } from "@/components/ui/tooltip";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { BarItem } from "@/components/layout/bar";
import Segmented from "@/components/editor/shell/Segmented.vue";
import WorkbenchBar from "@/components/editor/shell/WorkbenchBar.vue";
import EvidencePicker from "@/components/editor/annotations/parts/EvidencePicker.vue";
import DraftCard from "@/components/editor/annotations/margin/DraftCard.vue";
import { reattachInEditor } from "@/components/editor/annotations/reattachInEditor";
import CitationSites from "@/components/verify/CitationSites.vue";
import ClaimDetails from "@/components/verify/ClaimDetails.vue";
import EvidencePane from "@/components/verify/EvidencePane.vue";
import MarkDetails from "@/components/verify/MarkDetails.vue";
import QueueList from "@/components/verify/QueueList.vue";
import QueueFilters from "@/components/verify/QueueFilters.vue";
import ReviewStateSelect from "@/components/verify/ReviewStateSelect.vue";
import SentencePane from "@/components/verify/SentencePane.vue";
import { useSentenceView } from "@/components/verify/useSentenceMark";
import { useVerifyQueue } from "@/components/verify/useVerifyQueue";
import { useClaimEdits } from "@/components/verify/useClaimEdits";
import { useUnlinkedCitations } from "@/components/verify/useUnlinkedCitations";
import { queueStart, useVerifyHistory } from "@/components/verify/useVerifyHistory";
import { useVerifyGroups } from "@/components/verify/useVerifyGroups";
import AssignGroupPopover from "@/components/verify/groups/AssignGroupPopover.vue";
import GroupScopeBar from "@/components/verify/groups/GroupScopeBar.vue";
import GroupsDialog from "@/components/verify/groups/GroupsDialog.vue";
import SignOffDialog from "@/components/verify/groups/SignOffDialog.vue";
import { useValidationGroups } from "@/components/verify/groups/useValidationGroups";
import { useProjectShell } from "@/components/layout/projectShell";
import { itemFiles } from "@/lib/annotations/claimFilters";
import { ALL_GROUPS, inScope, scopeLabel } from "@/lib/annotations/groups";
import { canDecide, keyAction, type VerifyAction } from "@/lib/annotations/review";
import { isSourceEvidence, type Evidence, type ScanSite } from "@/lib/annotations/types";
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
const details = ref<InstanceType<typeof ClaimDetails> | null>(null);
/** Share-link guests read the area; members review (commenters) and edit (editors). */
const member = !a.ctx.shareToken;
const canReview = computed(() => member && a.rights.value.comment);
const canEdit = computed(() => member && a.rights.value.claim);
const edits = useClaimEdits(q);
const cites = useUnlinkedCitations(a);
const citations = computed(() => q.filter.value === "citations");
const toggleCitations = () => (q.filter.value = citations.value ? "open" : "citations");
const sites = computed(() => cites.unlinked.value.filter((s) => !q.refine.file || s.file_id === q.refine.file));
const counts = computed(() => ({ ...(q.counts.value ?? {}), citations: sites.value.length }));
const files = computed(() => itemFiles(q.queue.value?.items ?? [], cites.unlinked.value, a.pathOf));
/** The group switch's items: what the checker-status counts are over. */
/** From this width (px) the queue column puts the review state beside the group switch, in one row. */
const WIDE_QUEUE = 480;
const queueTop = ref<HTMLElement | null>(null);
const { width: queueWidth } = useElementSize(queueTop);
const wideQueue = computed(() => queueWidth.value >= WIDE_QUEUE);
/** The group switch's choice by name, for its chip under the filters. */
const groupName = computed(() => (q.scope.value === ALL_GROUPS ? null : scopeLabel(q.scope.value, vg.store.groups, t)));
const inGroup = computed(() => (q.queue.value?.items ?? []).filter((i) => inScope(i, q.scope.value)));
const claim = computed(() => (q.current.value?.type === "claim" ? q.current.value : null));
const checking = computed(() => !!claim.value && !!edits.checks.get(claim.value.id)?.running);
const reviewed = computed(() => !!claim.value?.review && claim.value.review.state !== "unverified");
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
    reject: () => canReview.value && decidable.value && void details.value?.startReject(),
    skip: () => q.go(1),
    next: () => q.go(1),
    prev: () => q.go(-1),
    editor: openEditor,
    add: () => canReview.value && (picking.value = true),
    removeMark: () => canReview.value && void q.removeMark(),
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

/** A cite site's sentence in the editor (the PDF follows). */
const openSite = (s: ScanSite) => a.ctx.openFile(s.file_id, { from: s.start, to: s.end }, { pdf: true });

/** "Create claim" on a cite site: the claim is made, the area shows it and suggests evidence. */
async function createFromSite(site: ScanSite) {
    const made = await cites.create(site);
    if (!made) return;
    q.filter.value = "all";
    q.currentId.value = made.id;
    await q.load();
    void edits.suggest();
}
</script>

<template>
    <div class="flex h-full min-h-0 w-full flex-col" data-verify-view>
        <WorkbenchBar>
            <BarItem :priority="30" hideable><span class="text-sm font-medium">{{ t("annotations.verify.title") }}</span></BarItem>
            <BarItem :priority="55" compact>
                <template #default="{ compact }">
                    <TooltipHint :text="t('annotations.verify.citations.toggle')">
                        <Button
                            size="sm"
                            variant="ghost"
                            class="h-7 gap-1 px-2 text-xs"
                            :class="citations && 'bg-accent'"
                            :aria-pressed="citations"
                            :aria-label="compact ? t('annotations.verify.filter.citations') : undefined"
                            data-verify-filter="citations"
                            @click="toggleCitations"
                        >
                            <Quote class="size-3.5" /><template v-if="!compact">{{ t("annotations.verify.filter.citations") }}</template><span class="text-muted-foreground tabular-nums">{{ sites.length }}</span>
                        </Button>
                    </TooltipHint>
                </template>
                <template #menu>
                    <DropdownMenuItem @select="toggleCitations"><Quote />{{ t("annotations.verify.filter.citations") }} ({{ sites.length }})</DropdownMenuItem>
                </template>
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
            <div v-else-if="citations" class="flex min-h-0 flex-1 flex-col">
                <QueueFilters :model-value="q.refine" :items="inGroup" :files="files" :statuses="false" @update:model-value="(v) => Object.assign(q.refine, v)" />
                <p v-if="a.notice.value" class="px-3 py-1 text-xs text-destructive">{{ a.notice.value }}</p>
                <CitationSites :sites="sites" :can-create="canEdit" :busy="a.busy.value" :loaded="cites.loaded.value" @open="openSite" @create="createFromSite" @refresh="cites.load()" />
            </div>
            <div v-else-if="!q.queue.value?.items.length" class="flex flex-1 items-center justify-center p-6 text-center text-sm text-muted-foreground">
                <p class="max-w-md">{{ t("annotations.verify.noClaims") }}</p>
            </div>
            <ResizablePanelGroup v-else direction="horizontal" :auto-save-id="splitterSaveId(a.ctx.projectId, 'verify')" class="min-h-0 flex-1">
                <ResizablePanel :default-size="22" :min-size="14" :max-size="40" class="flex min-h-0 flex-col">
                    <div ref="queueTop" class="flex shrink-0 flex-col" data-verify-queue-filters :data-wide="wideQueue || undefined">
                        <GroupScopeBar v-model:scope="q.scope.value" v-model:by-group="g.byGroup.value" :vg="vg" :half="wideQueue" @manage="g.managing.value = true" @export="(f) => vg.exportReport(f, vg.store.byId(q.scope.value))">
                            <ReviewStateSelect v-if="wideQueue" v-model="q.filter.value" :counts="counts" trigger-class="ml-0.5 min-w-0 flex-1 basis-0" />
                        </GroupScopeBar>
                        <QueueFilters
                            v-model:filter="q.filter.value"
                            :review-state="!wideQueue"
                            v-model:scope="q.scope.value"
                            :model-value="q.refine"
                            :items="inGroup"
                            :files="files"
                            :counts="counts"
                            :group-name="groupName"
                            @update:model-value="(v) => Object.assign(q.refine, v)"
                        />
                    </div>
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
                                <TooltipButton v-if="claim && canReview" variant="ghost" size="icon-xs" :disabled="checking" :tooltip="t('annotations.claims.checkNow')" data-verify-check @click="edits.check()">
                                    <LoaderCircle v-if="checking" class="animate-spin" /><Bot v-else />
                                </TooltipButton>
                                <DropdownMenu v-if="claim && canEdit">
                                    <DropdownMenuTrigger as-child>
                                        <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.verify.more')" data-verify-more><Ellipsis /></TooltipButton>
                                    </DropdownMenuTrigger>
                                    <DropdownMenuContent align="end">
                                        <DropdownMenuItem variant="destructive" :disabled="q.busy.value" data-verify-action="delete" @select="edits.remove()"><Trash2 />{{ t("annotations.claims.remove") }}</DropdownMenuItem>
                                    </DropdownMenuContent>
                                </DropdownMenu>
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
                            <!-- Scrolling beside the PDF: the box reaches 4 px into the padding around it, so the 3 px
                                 focus ring of a field in it (the reject note) is not cut off at its edges. -->
                            <div class="shrink-0 space-y-3" :class="pdfShown && '-m-1 max-h-[40%] overflow-auto p-1'" data-verify-details>
                                <MarkDetails v-if="q.current.value.type === 'statement'" :item="q.current.value" :hint="canReview" class="text-xs" />
                                <div v-if="sentencePane?.draft" class="rounded-md bg-muted/50 p-2.5" data-verify-draft>
                                    <DraftCard :draft="sentencePane.draft" :a="a" />
                                </div>
                                <ClaimDetails
                                    v-if="claim"
                                    ref="details"
                                    :claim="claim"
                                    :group-name="g.currentGroup.value?.name ?? null"
                                    :can-keep="canReview"
                                    :can-edit="canEdit"
                                    :busy="q.busy.value"
                                    :manual-check="edits.checks.get(claim.id) ?? null"
                                    :candidates="edits.candidates.get(claim.id) ?? null"
                                    @review="(s, n) => q.review(s, n)"
                                    @confirm="edits.confirmPosition()"
                                    @reattach="reattach()"
                                    @open="(id, r, k) => a.openEvidence(id, r, k)"
                                    @add="edits.addCandidate"
                                />
                                <EvidencePicker v-if="picking" @pick="picked" @attach="attached" @cancel="picking = false" />
                                <p v-if="q.error.value || a.notice.value || pdfNotice" class="text-xs text-destructive">{{ q.error.value || a.notice.value || pdfNotice }}</p>
                            </div>
                        </div>
                        <div v-if="canReview" class="flex shrink-0 flex-wrap items-center gap-1.5 bg-panel-header px-2 py-1.5" data-verify-actions>
                            <Button v-if="claim && !decidable" size="xs" variant="outline" :disabled="q.busy.value || !a.rights.value.claim" data-verify-action="reattach" @click="reattach()"><Link2 />{{ t("annotations.anchor.reattach") }}</Button>
                            <template v-else-if="claim">
                                <Button size="xs" :disabled="q.busy.value" data-verify-action="verify" @click="ACTIONS.verify()"><Check />{{ t("annotations.verification.verify") }}<kbd class="ml-1 opacity-70">V</kbd></Button>
                                <Button size="xs" variant="outline" :disabled="q.busy.value" data-verify-action="reject" @click="ACTIONS.reject()"><X />{{ t("annotations.verification.reject") }}<kbd class="ml-1 opacity-70">R</kbd></Button>
                                <Button v-if="reviewed" size="xs" variant="ghost" :disabled="q.busy.value" data-verify-action="reset" @click="q.review('unverified')"><RotateCcw />{{ t("annotations.verification.reset") }}</Button>
                            </template>
                            <Button v-else size="xs" variant="outline" :disabled="q.busy.value" data-verify-action="remove-mark" @click="ACTIONS.removeMark()">{{ t("annotations.verify.removeMark") }}<kbd class="ml-1 opacity-70">D</kbd></Button>
                            <Button size="xs" variant="ghost" data-verify-action="skip" @click="ACTIONS.skip()"><SkipForward />{{ t("annotations.verify.skip") }}<kbd class="ml-1 opacity-70">S</kbd></Button>
                            <Button size="xs" variant="ghost" data-verify-action="add" @click="ACTIONS.add()"><Plus />{{ t("annotations.verify.addEvidence") }}<kbd class="ml-1 opacity-70">A</kbd></Button>
                            <Button v-if="claim && canEdit" size="xs" variant="ghost" :disabled="q.busy.value" data-verify-action="suggest" @click="edits.suggest()"><Sparkles />{{ t("annotations.claims.suggest") }}</Button>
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
                        <p v-if="!pdfShown && canReview" class="shrink-0 px-3 py-1 text-[11px] text-muted-foreground">{{ t("annotations.verify.keys") }}</p>
                    </div>
                    <p v-else class="p-6 text-sm text-muted-foreground">{{ t("annotations.verify.empty") }}</p>
                </ResizablePanel>
                <ResizableHandle />
                <ResizablePanel :default-size="40" :min-size="25" class="flex min-h-0 flex-col">
                    <EvidencePane v-if="q.current.value" :item="q.current.value" :can-edit="canEdit && !!claim" @open="openEvidence" @remove="edits.removeEvidence" />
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
