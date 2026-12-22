<script setup lang="ts">
/**
 * The project's ONE paper list (side panel of Related work): a filter, the states as
 * compact pills (all / ready / processing / missing PDF / failed, with counts), one row
 * per paper (PaperRow), in the order of the citation labels in front of them ("[1]", "[2]", …;
 * papers the PDF does not cite last). Clicking a row opens the paper in the main area
 * (`related/:paperId`; ↑/↓ walk the rows, Enter opens, lib/rowList.ts); editors upload a missing PDF inline, edit the note, flip the
 * confidential flag and remove a paper right in the row; everyone opens a paper's BibTeX entry there.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";
import { useCiteLabelsStore } from "@/lib/citeLabels";
import { paperTitle } from "@/lib/paper";
import { relatedState } from "@/lib/relatedApi";
import { useRowListKeys } from "@/lib/rowList";
import type { ProjectPaper, RelatedState } from "@/types";
import PaperBibtexDialog from "./PaperBibtexDialog.vue";
import PaperRow from "./PaperRow.vue";
import { useRelatedPapers } from "./useRelatedPapers";
import { confirmUnflag } from "@/lib/confidentialConfirm";

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const { ctx, store } = useRelatedPapers();
const cites = useCiteLabelsStore();
const q = ref("");
const state = ref<RelatedState | "">("");
const STATES: RelatedState[] = ["ready", "processing", "missing", "failed"];

const chips = computed(() => [
    { value: "" as const, label: t("library.filters.all", { n: store.papers.length }) },
    ...STATES.filter((s) => store.counts[s] || state.value === s)
        .map((s) => ({ value: s, label: `${t(`library.states.${s}`)} ${store.counts[s]}` })),
]);

function matches(p: ProjectPaper, needle: string): boolean {
    if (!needle) return true;
    const hay = [p.title, p.ref, p.key, p.doi, p.arxiv_id, p.venue, p.note, String(p.year ?? ""), ...p.authors.map((a) => a.name)];
    return hay.some((s) => s?.toLowerCase().includes(needle));
}
const rows = computed(() => {
    const needle = q.value.trim().toLowerCase();
    return cites.inOrder(store.papers.filter((p) => (!state.value || relatedState(p.state) === state.value) && matches(p, needle)));
});
const activeId = computed(() => (typeof route.params.paperId === "string" ? route.params.paperId : null));
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

// ---- Changing, uploading, removing ------------------------------------------------------------
const busyId = ref<string | null>(null);
const rowError = ref<string | null>(null);

async function act(p: ProjectPaper, fn: () => Promise<ProjectPaper | null>) {
    busyId.value = p.id;
    rowError.value = null;
    try {
        const next = await fn();
        if (next) store.upsert(next);
    } catch (err) {
        rowError.value = errorText(err);
    } finally {
        busyId.value = null;
    }
}
async function patch(p: ProjectPaper, body: { confidential?: boolean; note?: string }) {
    const unflag = body.confidential === false && p.confidential;
    if (unflag && !(await confirmUnflag("paper", p.title || p.ref || ""))) return;
    await act(p, () => ctx.api.value!.update(p.id, unflag ? { ...body, confirm: true } : body));
}
const upload = (p: ProjectPaper, file: File) =>
    act(p, async () => (await ctx.api.value!.upload(file, { paperId: p.id })).paper);
const bibtexFor = ref<string | null>(null);
const bibtexOpen = computed({
    get: () => bibtexFor.value !== null,
    set: (on: boolean) => {
        if (!on) bibtexFor.value = null;
    },
});

function remove(p: ProjectPaper) {
    if (!window.confirm(t("library.row.confirmRemove", { title: paperTitle(p) }))) return;
    void act(p, async () => {
        await ctx.api.value!.remove(p.id);
        store.drop(p.id);
        if (activeId.value === p.id) void router.push(ctx.to("related"));
        return null;
    });
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col" data-related-sidebar>
        <div class="shrink-0 space-y-1.5 px-2 pt-2 pb-1.5">
            <Input
                v-model="q"
                :placeholder="t('library.sidebar.filter')"
                :aria-label="t('library.filters.search')"
                class="h-7 px-2 text-xs md:text-xs"
                data-related-filter
            />
            <div v-if="store.papers.length" class="flex flex-wrap gap-1 phone:gap-x-2 phone:gap-y-6 phone:py-3" role="radiogroup" :aria-label="t('library.filters.state')">
                <button
                    v-for="c in chips"
                    :key="c.value"
                    type="button"
                    role="radio"
                    :aria-checked="state === c.value"
                    class="rounded-full px-2 py-px text-[11px] whitespace-nowrap tabular-nums transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                    :class="state === c.value ? 'bg-foreground text-background' : 'bg-muted text-muted-foreground hover:text-foreground'"
                    :data-state-chip="c.value || 'all'"
                    @click="state = c.value"
                >
                    {{ c.label }}
                </button>
            </div>
        </div>
        <p v-if="rowError || store.error" class="px-3 py-1 text-xs text-destructive">{{ rowError || store.error }}</p>
        <div class="min-h-0 flex-1 overflow-auto">
            <p v-if="!store.loading && !store.papers.length" class="px-3 py-2 text-xs text-muted-foreground">
                {{ ctx.canEdit.value ? t("library.sidebar.empty") : t("library.sidebar.emptyReadOnly") }}
            </p>
            <p v-else-if="store.papers.length && !rows.length" class="px-3 py-2 text-xs text-muted-foreground">{{ t("library.filters.none") }}</p>
            <ul ref="list" class="divide-y divide-border/60">
                <li v-for="p in rows" :key="p.id">
                    <PaperRow
                        :paper="p"
                        :to="ctx.to('paper', { paperId: p.id })"
                        :can-edit="ctx.canEdit.value"
                        :active="activeId === p.id"
                        :busy="busyId === p.id"
                        @patch="(b) => patch(p, b)"
                        @upload="(f) => upload(p, f)"
                        @remove="remove(p)"
                        @bibtex="bibtexFor = p.id"
                    />
                </li>
            </ul>
        </div>
        <PaperBibtexDialog v-model:open="bibtexOpen" :paper-id="bibtexFor" />
    </div>
</template>
