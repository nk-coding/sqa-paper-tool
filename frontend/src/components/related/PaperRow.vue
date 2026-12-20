<script setup lang="ts">
/**
 * One paper in the side-panel list: title and short meta (authors · year · key ·
 * claims) open the paper in the main area; the project's note below, plain text (a click on it opens
 * the paper like the rest of the row; it is edited only from the note action, so it is never opened
 * by accident). A paper
 * without a PDF (or whose analysis failed) shows its upload button inline; the
 * state pill is shown unless the paper is ready. Over the row's end on hover, or once Tab moves
 * into them from the focused row (VS Code style; the layout never changes, so hovering does not
 * re-wrap the title, and a row focused by the arrows keeps its title readable): BibTeX (the
 * paper's entry, for everyone) and, for editors, note, confidential flag and remove. A ready paper analysed
 * without GROBID (no sections, references, citations) carries a "partial" pill.
 */
import { computed, nextTick, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, type RouteLocationRaw } from "vue-router";
import { Braces, FileUp, Lock, LockOpen, StickyNote, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TooltipHint } from "@/components/ui/tooltip";
import { authorShort, paperTitle } from "@/lib/paper";
import { relatedState } from "@/lib/relatedApi";
import type { ProjectPaper } from "@/types";
import MetaParts from "./MetaParts.vue";
import RelatedStatePill from "./RelatedStatePill.vue";
import RowActionsToggle from "@/components/mobile/RowActionsToggle.vue";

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
    <div
        class="group row-focus relative flex items-start gap-1.5 py-1.5 pr-2 pl-3 phone:min-h-11 phone:items-center phone:pr-3"
        :class="[active ? 'bg-accent' : 'hover:bg-accent/60', busy && 'opacity-50']"
        :data-paper="paper.id"
        data-row
    >
        <div class="min-w-0 flex-1">
            <RouterLink :to="to" class="block after:absolute after:inset-0 after:content-['']" :aria-current="active ? 'page' : undefined" data-row-main>
                <span class="line-clamp-2 text-xs leading-snug font-medium break-words">{{ paperTitle(paper) }}</span>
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

        <div class="flex shrink-0 items-center gap-0.5 pt-px">
            <TooltipButton v-if="needsPdf" variant="ghost" size="icon-xs" class="relative z-10" :tooltip="t('library.row.uploadPdf')" data-upload-pdf @click="picker?.click()">
                <FileUp class="size-3.5" />
            </TooltipButton>
            <span class="relative z-10 flex items-center gap-1 group-hover:invisible group-has-[[data-row-actions]_:focus-visible]:invisible">
                <TooltipHint v-if="paper.confidential" :text="t('library.row.confidentialOn')">
                    <Lock class="size-3 text-muted-foreground" :aria-label="t('library.row.confidential')" />
                </TooltipHint>
                <RelatedStatePill v-if="state !== 'ready'" :state="paper.state" />
                <TooltipHint v-else-if="partial" :text="t('library.row.partialHint')">
                    <span class="inline-flex items-center rounded-md bg-accent-amber/15 px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap text-accent-amber" data-partial>
                        {{ t("library.row.partial") }}
                    </span>
                </TooltipHint>
            </span>
            <!-- Overlaid on the row's end (opaque, in the row's tint) so showing them never re-wraps the title.
                 In the focused row they are laid out but transparent (Tab reaches them), and show
                 only when one of them has the keyboard focus: arrowing through rows never covers a title. -->
            <span
                class="pointer-events-none absolute top-1 right-2 z-10 hidden rounded-md bg-background opacity-0 group-focus-within:flex group-hover:pointer-events-auto group-hover:flex group-hover:opacity-100 has-[:focus-visible]:opacity-100"
                data-row-actions
            >
                <span class="flex items-center gap-0.5 rounded-md" :class="active ? 'bg-accent' : 'bg-accent/60'">
                    <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('library.bibtex.actionHint')" data-row-bibtex @click="emit('bibtex')">
                        <Braces class="size-3.5" />
                    </TooltipButton>
                    <TooltipButton
                        v-if="canEdit && !editing"
                        variant="ghost"
                        size="icon-xs"
                        :tooltip="paper.note ? t('library.row.editNote') : t('library.row.addNote')"
                        data-row-note
                        @click="editNote"
                    >
                        <StickyNote class="size-3.5" />
                    </TooltipButton>
                    <TooltipButton
                        v-if="canEdit && !paper.confidential_locked"
                        variant="ghost"
                        size="icon-xs"
                        :tooltip="paper.confidential ? t('library.row.confidentialOn') : t('library.row.confidentialOff')"
                        :aria-pressed="paper.confidential"
                        data-confidential
                        @click="emit('patch', { confidential: !paper.confidential })"
                    >
                        <Lock v-if="paper.confidential" class="size-3.5" />
                        <LockOpen v-else class="size-3.5 text-muted-foreground" />
                    </TooltipButton>
                    <TooltipButton v-if="canEdit" variant="ghost" size="icon-xs" :tooltip="t('library.row.remove')" @click="emit('remove')">
                        <X class="size-3.5" />
                    </TooltipButton>
                </span>
            </span>
            <RowActionsToggle />
            <input v-if="canEdit" ref="picker" type="file" accept="application/pdf,.pdf" class="hidden" @change="picked" />
        </div>
    </div>
</template>
