<script setup lang="ts">
/**
 * BibTeX import into the project's related work: paste, choose or drop a .bib (`initial`: the text of
 * one dropped on the Literature panel, previewed at once),
 * preview how each entry matches the papers in the house (existing = its PDF
 * and analysis are reused, new, ambiguous; PDF or not) and what could not be read, then
 * import the selected entries: every paper at first, not what is ambiguous or no paper
 * (websites, software). Entries without a PDF land as "missing PDF".
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import FileDrop from "@/components/common/FileDrop.vue";
import { preselected } from "./bibtexEntry";
import { isBibFile } from "./droppedFiles";
import { errorText } from "@/lib/api";
import type { BibtexImportCounts, RelatedApi } from "@/lib/relatedApi";
import type { BibtexPreviewRow, BibtexProblem } from "@/types";
import BibtexEntryTable from "./BibtexEntryTable.vue";

const props = defineProps<{ api: RelatedApi; initial?: string | null }>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ imported: [counts: BibtexImportCounts] }>();
const { t } = useI18n();

const text = ref("");
const rows = ref<BibtexPreviewRow[]>([]);
const problems = ref<BibtexProblem[]>([]);
const selected = ref<Set<string>>(new Set());
const error = ref<string | null>(null);
const busy = ref(false);
const file = ref<HTMLInputElement | null>(null);

async function pick(e: Event) {
    const f = (e.target as HTMLInputElement).files?.[0];
    if (f) text.value = await f.text();
}
/** A .bib dropped on the dialog fills the field and is previewed. */
async function dropped(files: File[]) {
    const f = files.find(isBibFile);
    if (!f) return;
    text.value = await f.text();
    await preview();
}
watch(() => [open.value, props.initial] as const, ([on, initial]) => {
    if (!on || !initial) return;
    rows.value = [];
    text.value = initial;
    void preview();
}, { immediate: true });
async function preview() {
    busy.value = true;
    error.value = null;
    try {
        ({ rows: rows.value, problems: problems.value } = await props.api.bibtexPreview(text.value));
        selected.value = preselected(rows.value);
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
async function commit() {
    busy.value = true;
    try {
        const res = await props.api.bibtexImport(text.value, [...selected.value]);
        open.value = false;
        rows.value = [];
        text.value = "";
        emit("imported", res);
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
const count = computed(() => selected.value.size);
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="sm:max-w-3xl">
            <DialogHeader>
                <DialogTitle>{{ t("collections.bibtex.title") }}</DialogTitle>
                <DialogDescription>{{ t("collections.bibtex.hint") }}</DialogDescription>
            </DialogHeader>
            <FileDrop v-if="!rows.length" any-file :label="t('collections.bibtex.drop')" class="space-y-2" data-bibtex-drop @files="dropped">
                <Textarea v-model="text" rows="10" class="font-mono text-xs" placeholder="@article{…}" />
                <Button variant="outline" size="sm" @click="file?.click()">{{ t("collections.bibtex.choose") }}</Button>
                <input ref="file" type="file" accept=".bib,text/plain" class="hidden" @change="pick" />
            </FileDrop>
            <BibtexEntryTable v-else v-model:selected="selected" :rows="rows" :problems="problems" />
            <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
            <DialogFooter>
                <Button variant="outline" @click="open = false">{{ t("shell.common.cancel") }}</Button>
                <Button v-if="!rows.length" :disabled="busy || !text.trim()" @click="preview">{{ t("collections.bibtex.preview") }}</Button>
                <Button v-else :disabled="busy || !count" @click="commit">{{ t("collections.bibtex.commit", { n: count }, count) }}</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
