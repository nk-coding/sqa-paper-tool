<script setup lang="ts">
/**
 * The Review panel of the project rail (ADR 11): the manuscript's comments, claims and suggestions as
 * a list of rows in reading order, beside the editor and the PDF instead of between them.
 *
 * Header: the panel band (title, *Document | This file* in the source layouts, collapse), then the
 * kind chips with previous / next and resolved on/off (MarginFilterBar; the review-all menu there in
 * *This file*), then the validation-group filter. Body: a draft being written (phase 1 of ADR 11: in
 * the panel), the pinned group (orphaned items; in the *PDF* layout also items the PDF does not show),
 * then the rows, grouped by file with *Document*. The focused row expands into its card; Escape or a
 * click on the empty list folds it. Rows follow the list rules (lib/rowList.ts). A claim's row takes
 * paper items and source spans dragged from the literature as evidence.
 */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { BarItem } from "@/components/layout/bar";
import ReviewAllMenu from "@/components/editor/trackChanges/ReviewAllMenu.vue";
import { useValidationGroups } from "@/components/verify/groups/useValidationGroups";
import { reviewScope, setReviewScope, type ReviewScope } from "@/lib/annotations/reviewPanel";
import { useRowListKeys } from "@/lib/rowList";
import PanelHeader from "../../shell/PanelHeader.vue";
import Segmented from "../../shell/Segmented.vue";
import { useSession } from "../../shell/inject";
import { useClaimActions } from "../claimActions";
import DraftCard from "../margin/DraftCard.vue";
import MarginFilterBar from "../margin/MarginFilterBar.vue";
import MarginGroupFilter from "../margin/MarginGroupFilter.vue";
import { useEvidenceCardDrop } from "../margin/useEvidenceCardDrop";
import ReattachForm from "../parts/ReattachForm.vue";
import { useAnnotations } from "../useAnnotations";
import ReviewGroupHeader from "./ReviewGroupHeader.vue";
import ReviewPanelItem from "./ReviewPanelItem.vue";
import { useReviewPanel } from "./useReviewPanel";

const { t } = useI18n();
const session = useSession();
const a = useAnnotations();
const { store, rights, notice, busy, confirmReattach } = a;
const claimActions = useClaimActions(a);
const cardDrop = useEvidenceCardDrop(a, claimActions);
const vg = useValidationGroups(a);
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);
const p = useReviewPanel(a, session, list);

const scopeOptions = computed(() => [
    { value: "document" as const, label: t("annotations.panel.document") },
    { value: "file" as const, label: t("annotations.panel.file") },
]);
const scope = computed<ReviewScope>({ get: () => reviewScope.scope, set: setReviewScope });
const listed = (key: string) => [...p.sorted.value.rows, ...p.sorted.value.orphaned, ...p.sorted.value.notInPdf].some((e) => e.key === key);
/** Re-attaching an item that has no row here (another file in *This file*, a filtered kind): on top. */
const reattachPinned = computed(() => !!store.reattaching && !listed(store.reattaching.id));
const pinned = computed(() => [...p.sorted.value.orphaned, ...p.sorted.value.notInPdf]);
const pinnedLabel = computed(() => {
    const { orphaned, notInPdf } = p.sorted.value;
    const parts = [];
    if (orphaned.length) parts.push(t("annotations.margin.orphaned", { n: orphaned.length }));
    if (notInPdf.length) parts.push(t("annotations.margin.notInPdf", { n: notInPdf.length }));
    return parts.join(" · ");
});
const PINNED = "\u0000pinned";
const toggle = (key: string | null) => (p.folded.has(key) ? p.folded.delete(key) : p.folded.add(key));

/** A new draft: put the cursor into its first field. */
const draftBox = ref<HTMLElement | null>(null);
watch(() => store.draft, async (d) => {
    if (!d) return;
    await nextTick();
    draftBox.value?.querySelector<HTMLElement>("textarea, input")?.focus({ preventScroll: true });
    draftBox.value?.scrollIntoView?.({ block: "nearest" });
});

/** Escape on a row (not in a field) folds the open one. */
function onKeydown(e: KeyboardEvent) {
    if (e.key !== "Escape" || !store.focus) return;
    const el = e.target as HTMLElement;
    if (el !== list.value && !el.hasAttribute("data-row-main")) return;
    e.preventDefault();
    store.clearFocus();
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-review-panel>
        <PanelHeader :title="t('shell.project.review')">
            <BarItem v-if="!p.pdfLayout.value" :priority="80">
                <Segmented v-model="scope" :options="scopeOptions" size="row" :label="t('annotations.panel.scope')" data-review-scope />
            </BarItem>
        </PanelHeader>
        <MarginFilterBar :counts="p.counts.value" :resolved="p.resolved.value" :position="p.position.value" @step="p.step">
            <ReviewAllMenu v-if="rights.decide && p.scope.value === 'file'" :file-id="p.activeFile.value" />
        </MarginFilterBar>
        <MarginGroupFilter :groups="vg.store.groups" />
        <p v-if="notice || store.error" class="shrink-0 px-3 py-1 text-xs text-destructive">{{ notice || store.error }}</p>
        <div v-if="store.draft" ref="draftBox" class="shrink-0 border-b border-border border-l-2 border-l-ring p-2.5 text-xs" data-review-draft>
            <DraftCard :draft="store.draft" :a="a" />
        </div>
        <div v-if="reattachPinned && store.reattaching" class="shrink-0 border-b border-border p-2.5">
            <ReattachForm :target="store.reattaching" :picked="store.picked" :busy="busy === 'reattach'" @confirm="confirmReattach" @cancel="store.cancelReattach()" />
        </div>
        <div ref="list" class="min-h-0 flex-1 overflow-y-auto" data-review-list @click.self="store.clearFocus()" @keydown="onKeydown">
            <p v-if="p.scope.value === 'file' && !p.activeFile.value" class="p-4 text-xs text-muted-foreground">{{ t("annotations.margin.noFile") }}</p>
            <p v-else-if="p.empty.value" class="p-4 text-xs text-muted-foreground" data-review-empty>
                {{ rights.comment ? t("annotations.panel.emptyHint") : t("annotations.panel.empty") }}
            </p>
            <section v-if="pinned.length" data-review-pinned>
                <ReviewGroupHeader :label="pinnedLabel" :open="!p.folded.has(PINNED)" @toggle="toggle(PINNED)" />
                <template v-if="!p.folded.has(PINNED)">
                    <ReviewPanelItem v-for="e in pinned" :key="e.key" :entry="e" :a="a" :claim-actions="claimActions" :drop="cardDrop" :in-group="false" :pdf-layout="p.pdfLayout.value" @open="p.open(e)" />
                </template>
            </section>
            <template v-if="p.groups.value">
                <section v-for="g in p.groups.value" :key="g.fileId ?? ''" :data-review-file="g.fileId">
                    <ReviewGroupHeader
                        :label="g.path"
                        :count="g.entries.length"
                        :open="!p.folded.has(g.fileId)"
                        :file-id="g.fileId"
                        :review-all="rights.decide && g.entries.some((e) => e.kind === 'suggestion')"
                        :active="g.fileId === p.activeFile.value && !p.pdfLayout.value"
                        @toggle="toggle(g.fileId)"
                    />
                    <template v-if="!p.folded.has(g.fileId)">
                        <ReviewPanelItem v-for="e in g.entries" :key="e.key" :entry="e" :a="a" :claim-actions="claimActions" :drop="cardDrop" in-group :pdf-layout="p.pdfLayout.value" @open="p.open(e)" />
                    </template>
                </section>
            </template>
            <template v-else>
                <ReviewPanelItem v-for="e in p.sorted.value.rows" :key="e.key" :entry="e" :a="a" :claim-actions="claimActions" :drop="cardDrop" in-group :pdf-layout="p.pdfLayout.value" @open="p.open(e)" />
            </template>
        </div>
    </div>
</template>
