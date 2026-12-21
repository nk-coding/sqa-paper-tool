<script setup lang="ts">
/**
 * BibTeX import into the project's related work: paste, choose or drop a .bib (`initial`: the text of
 * one dropped on the Literature panel, previewed at once),
 * preview how each entry matches the papers in the house (existing = its PDF
 * and analysis are reused, new, ambiguous; PDF or not), then import the
 * selected entries. Entries without a PDF land as "missing PDF".
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import FileDrop from "@/components/common/FileDrop.vue";
import { isBibFile } from "./droppedFiles";
import { errorText } from "@/lib/api";
import type { BibtexImportCounts, RelatedApi } from "@/lib/relatedApi";
import type { BibtexPreviewRow } from "@/types";

const props = defineProps<{ api: RelatedApi; initial?: string | null }>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ imported: [counts: BibtexImportCounts] }>();
const { t } = useI18n();

const text = ref("");
const rows = ref<BibtexPreviewRow[]>([]);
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
        rows.value = await props.api.bibtexPreview(text.value);
        selected.value = new Set(rows.value.filter((r) => r.match !== "ambiguous").map((r) => r.key));
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
function toggle(key: string, on: boolean | "indeterminate") {
    const next = new Set(selected.value);
    if (on === true) next.add(key);
    else next.delete(key);
    selected.value = next;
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
const tone: Record<string, string> = {
    existing: "bg-house-in/15 text-house-in",
    new: "bg-primary/10 text-primary",
    ambiguous: "bg-accent-amber/15 text-accent-amber",
};
const count = computed(() => selected.value.size);
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-3xl">
            <DialogHeader>
                <DialogTitle>{{ t("collections.bibtex.title") }}</DialogTitle>
                <DialogDescription>{{ t("collections.bibtex.hint") }}</DialogDescription>
            </DialogHeader>
            <FileDrop v-if="!rows.length" any-file :label="t('collections.bibtex.drop')" class="space-y-2" data-bibtex-drop @files="dropped">
                <Textarea v-model="text" rows="10" class="font-mono text-xs" placeholder="@article{…}" />
                <Button variant="outline" size="sm" @click="file?.click()">{{ t("collections.bibtex.choose") }}</Button>
                <input ref="file" type="file" accept=".bib,text/plain" class="hidden" @change="pick" />
            </FileDrop>
            <div v-else class="max-h-96 overflow-auto rounded-md border">
                <table class="w-full text-xs">
                    <tbody class="divide-y">
                        <tr v-for="r in rows" :key="r.key">
                            <td class="w-8 px-2 py-1.5"><Checkbox :model-value="selected.has(r.key)" @update:model-value="(v) => toggle(r.key, v)" /></td>
                            <td class="px-2 py-1.5 font-mono">{{ r.key }}</td>
                            <td class="px-2 py-1.5">
                                <p class="line-clamp-1">{{ r.title }}</p>
                                <p class="font-mono text-[11px] text-muted-foreground">{{ r.identifier }}</p>
                            </td>
                            <td class="px-2 py-1.5"><span class="rounded-md px-1.5 py-0.5 text-[11px]" :class="tone[r.match]">{{ t(`collections.bibtex.match.${r.match}`) }}</span></td>
                            <td class="px-2 py-1.5 text-[11px] text-muted-foreground">{{ r.has_pdf ? t("collections.bibtex.hasPdf") : t("collections.bibtex.needsPdf") }}</td>
                        </tr>
                    </tbody>
                </table>
            </div>
            <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
            <DialogFooter>
                <Button variant="outline" @click="open = false">{{ t("shell.common.cancel") }}</Button>
                <Button v-if="!rows.length" :disabled="busy || !text.trim()" @click="preview">{{ t("collections.bibtex.preview") }}</Button>
                <Button v-else :disabled="busy || !count" @click="commit">{{ t("collections.bibtex.commit", { n: count }) }}</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
