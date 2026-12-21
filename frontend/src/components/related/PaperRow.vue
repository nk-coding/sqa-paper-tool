<script setup lang="ts">
/**
 * One paper in the side-panel list: title and short meta (authors · year · key ·
 * claims) open the paper in the main area; the project's note below, plain text (a click on it opens
 * the paper like the rest of the row; it is edited only from the note action, so it is never opened
 * by accident). A paper without a PDF (or whose analysis failed) shows its upload button inline; the
 * state pill is shown unless the paper is ready; a ready paper analysed without GROBID (no sections,
 * references, citations) carries a "partial" pill. Its actions are in a menu, never revealed on hover:
 * the "…" button at the row's end, a right-click on the row, or a long press on a phone open the same
 * entries (`PaperRowMenuItems`): BibTeX entry for everyone; for editors upload, note, confidential
 * and remove.
 */
import { computed, nextTick, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, type RouteLocationRaw } from "vue-router";
import { Ellipsis, FileUp, Lock } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TooltipHint } from "@/components/ui/tooltip";
import CiteLabel from "@/components/common/CiteLabel.vue";
import { authorShort, paperTitle } from "@/lib/paper";
import { relatedState } from "@/lib/relatedApi";
import type { ProjectPaper } from "@/types";
import MetaParts from "./MetaParts.vue";
import RelatedStatePill from "./RelatedStatePill.vue";
import { ContextMenu, ContextMenuContent, ContextMenuTrigger } from "@/components/ui/context-menu";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { useLongPress } from "@/lib/longPress";
import { useViewport } from "@/lib/viewport";
import PaperRowMenuItems from "./PaperRowMenuItems.vue";

const props = defineProps<{ paper: ProjectPaper; to: RouteLocationRaw; canEdit: boolean; active?: boolean; busy?: boolean }>();
const emit = defineEmits<{
    patch: [patch: { confidential?: boolean; note?: string }];
    upload: [file: File];
    remove: [];
    bibtex: [];
}>();
const { t } = useI18n();

const editing = ref(false);
const draft = ref("");
const field = ref<InstanceType<typeof Input> | null>(null);
const picker = ref<HTMLInputElement | null>(null);
const state = computed(() => relatedState(props.paper.state));
const partial = computed(() => state.value === "ready" && !!props.paper.missing_layers?.length);
const needsPdf = computed(() => props.canEdit && (state.value === "missing" || state.value === "failed"));
const menuOpen = ref(false);
const rowEl = ref<HTMLElement | null>(null);
const { phone } = useViewport();
useLongPress(computed(() => (phone.value ? rowEl.value : null)), () => (menuOpen.value = true));
/** A menu closing gives the focus back to its trigger: not when it opened the note field. */
function keepNoteFocus(e: Event) {
    if (editing.value) e.preventDefault();
}
const act = {
    bibtex: () => emit("bibtex"),
    upload: () => picker.value?.click(),
    note: () => void editNote(),
    confidential: () => emit("patch", { confidential: !props.paper.confidential }),
    remove: () => emit("remove"),
};

async function editNote() {
    if (!props.canEdit) return;
    draft.value = props.paper.note;
    editing.value = true;
    await nextTick();
    field.value?.el?.focus();
}
function saveNote() {
    if (!editing.value) return;
    editing.value = false;
    if (draft.value.trim() !== props.paper.note) emit("patch", { note: draft.value.trim() });
}
function picked(e: Event) {
    const el = e.target as HTMLInputElement;
    if (el.files?.[0]) emit("upload", el.files[0]);
    el.value = "";
}
</script>

<template>
    <ContextMenu>
        <ContextMenuTrigger as-child>
            <div
                ref="rowEl"
                class="row-focus relative flex items-start gap-1.5 py-1.5 pr-2 pl-3 phone:min-h-11 phone:items-center phone:pr-3"
                :class="[active ? 'bg-accent' : 'hover:bg-accent/60', busy && 'opacity-50']"
                :data-paper="paper.id"
                data-row
            >
                <div class="min-w-0 flex-1">
                    <RouterLink :to="to" class="block after:absolute after:inset-0 after:content-['']" :aria-current="active ? 'page' : undefined" data-row-main>
                        <span class="line-clamp-2 text-xs leading-snug font-medium break-words"><CiteLabel :paper-id="paper.id" class="relative z-10 mr-1" />{{ paperTitle(paper) }}</span>
                        <span class="block truncate text-[11px] text-muted-foreground">
                            <MetaParts
                                :parts="[
                                    { text: authorShort(paper.authors) },
                                    { text: paper.year },
                                    { text: paper.key, mono: true },
                                    !!paper.claim_count && { text: t('library.row.claims', { n: paper.claim_count }, paper.claim_count) },
                                ]"
                            />
                        </span>
                    </RouterLink>
                    <Input
                        v-if="editing"
                        ref="field"
                        v-model="draft"
                        :placeholder="t('library.row.notePlaceholder')"
                        class="relative z-10 mt-1 h-6 px-2 text-[11px] md:text-[11px]"
                        @keydown.enter.prevent="saveNote"
                        @keydown.esc.prevent="editing = false"
                        @blur="saveNote"
                    />
                    <span v-else-if="paper.note" class="block truncate text-[11px] text-foreground/80" data-paper-note>{{ paper.note }}</span>
                </div>

                <div class="relative z-10 flex shrink-0 items-center gap-1 pt-px">
                    <TooltipButton v-if="needsPdf" variant="ghost" size="icon-xs" :tooltip="t('library.row.uploadPdf')" data-upload-pdf @click="picker?.click()">
                        <FileUp class="size-3.5" />
                    </TooltipButton>
                    <TooltipHint v-if="paper.confidential" :text="t('library.row.confidentialOn')">
                        <Lock class="size-3 text-muted-foreground" :aria-label="t('library.row.confidential')" />
                    </TooltipHint>
                    <RelatedStatePill v-if="state !== 'ready'" :state="paper.state" />
                    <TooltipHint v-else-if="partial" :text="t('library.row.partialHint')">
                        <span class="inline-flex items-center rounded-md bg-accent-amber/15 px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap text-accent-amber" data-partial>
                            {{ t("library.row.partial") }}
                        </span>
                    </TooltipHint>
                    <DropdownMenu v-model:open="menuOpen">
                        <DropdownMenuTrigger as-child>
                            <TooltipButton variant="ghost" size="icon-xs" class="text-muted-foreground" :tooltip="t('library.row.actions')" data-row-menu>
                                <Ellipsis class="size-3.5" />
                            </TooltipButton>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end" @close-auto-focus="keepNoteFocus">
                            <PaperRowMenuItems menu="dropdown" :paper="paper" :can-edit="canEdit" :needs-pdf="needsPdf" v-on="act" />
                        </DropdownMenuContent>
                    </DropdownMenu>
                    <input v-if="canEdit" ref="picker" type="file" accept="application/pdf,.pdf" class="hidden" @change="picked" />
                </div>
            </div>
        </ContextMenuTrigger>
        <ContextMenuContent @close-auto-focus="keepNoteFocus">
            <PaperRowMenuItems menu="context" :paper="paper" :can-edit="canEdit" :needs-pdf="needsPdf" v-on="act" />
        </ContextMenuContent>
    </ContextMenu>
</template>
