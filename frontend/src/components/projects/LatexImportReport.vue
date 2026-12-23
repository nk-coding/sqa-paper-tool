<script setup lang="ts">
/**
 * What the import of an ordinary LaTeX ZIP did (docs/guide/writing.md, "Import project"): the main file
 * and engine it guessed, changed right here, what was left out or converted, and *Move to Literature*
 * for each .bib with papers. Nothing moves until the user asks for it.
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import MoveBibDialog from "@/components/related/MoveBibDialog.vue";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errorText } from "@/lib/api";
import type { LatexImportReport } from "@/lib/projectArchive";
import { relatedApi } from "@/lib/relatedApi";
import { projectsApi } from "@/lib/writing/api";
import { ENGINES, type ProjectPatch } from "@/lib/writing/types";
import type { BibMoveResult } from "@/types";

const props = defineProps<{ report: LatexImportReport }>();
const { t } = useI18n();
const main = ref(props.report.main);
const engine = ref(props.report.engine);
const error = ref("");
/** The .bib whose move dialog is open, and those already done. */
const moving = ref<string | null>(null);
const moved = ref<Set<string>>(new Set());
const api = computed(() => relatedApi(props.report.project.id, null));

async function change(patch: ProjectPatch) {
    error.value = "";
    try {
        const project = await projectsApi.update(props.report.project.id, patch);
        main.value = project.main_path;
        engine.value = project.engine;
    } catch (err) {
        error.value = errorText(err);
    }
}
const setMain = (path: unknown) => typeof path === "string" && path !== main.value && void change({ main_path: path });
const setEngine = (e: unknown) => typeof e === "string" && e !== engine.value && void change({ engine: e as (typeof ENGINES)[number] });
function done(_result: BibMoveResult) {
    if (moving.value) moved.value = new Set([...moved.value, moving.value]);
}
</script>

<template>
    <div class="space-y-3 text-xs" data-latex-import-report>
        <p class="text-sm font-medium">{{ t("editor.archive.imported", { title: report.project.title }) }}</p>
        <div v-if="main" class="grid grid-cols-2 gap-3">
            <div class="min-w-0 space-y-1.5">
                <Label class="text-xs">{{ t("editor.latexImport.main") }}</Label>
                <Select :model-value="main" :disabled="report.documents.length < 2" @update:model-value="setMain">
                    <SelectTrigger class="w-full" size="sm" data-latex-import-main><SelectValue /></SelectTrigger>
                    <SelectContent><SelectItem v-for="d in report.documents" :key="d" :value="d">{{ d }}</SelectItem></SelectContent>
                </Select>
            </div>
            <div class="min-w-0 space-y-1.5">
                <Label class="text-xs">{{ t("editor.latexImport.engine") }}</Label>
                <Select :model-value="engine ?? undefined" @update:model-value="setEngine">
                    <SelectTrigger class="w-full" size="sm" data-latex-import-engine><SelectValue /></SelectTrigger>
                    <SelectContent><SelectItem v-for="e in ENGINES" :key="e" :value="e">{{ e }}</SelectItem></SelectContent>
                </Select>
            </div>
            <p v-if="report.engine_from" class="col-span-2 text-muted-foreground">{{ t(`editor.latexImport.engineFrom.${report.engine_from}`) }}</p>
        </div>
        <p v-for="n in report.notes" :key="n" class="rounded-md bg-accent-amber/15 px-3 py-2" :data-latex-import-note="n">{{ t(`editor.latexImport.note.${n}`, { path: main ?? "" }) }}</p>
        <p v-if="report.literature">{{ t("editor.latexImport.literature", { n: report.literature }, report.literature) }}</p>
        <div v-if="report.bibs.length" class="space-y-2" data-latex-import-bibs>
            <p>{{ t("editor.latexImport.bibs") }}</p>
            <div v-for="b in report.bibs" :key="b.id" class="flex items-center gap-3 rounded-md bg-muted px-3 py-2">
                <span class="min-w-0 flex-1 truncate font-mono">{{ b.path }}</span>
                <span class="shrink-0 text-muted-foreground">{{ moved.has(b.id) ? t("editor.latexImport.moved") : t("editor.latexImport.papers", { n: b.papers }, b.papers) }}</span>
                <Button v-if="!moved.has(b.id)" size="sm" variant="outline" class="h-7 shrink-0 text-xs" :data-latex-import-move="b.path" @click="moving = b.id">{{ t("editor.tree.moveBib") }}</Button>
            </div>
        </div>
        <p v-if="report.converted.length" class="text-muted-foreground">{{ t("editor.latexImport.converted", { files: report.converted.join(", ") }) }}</p>
        <div v-if="report.skipped.length" class="text-muted-foreground" data-latex-import-skipped>
            <p>{{ t("editor.latexImport.skipped") }}</p>
            <ul class="max-h-24 overflow-auto">
                <li v-for="s in report.skipped" :key="s.path"><span class="font-mono">{{ s.path }}</span>: {{ t(`editor.latexImport.reason.${s.reason}`) }}</li>
            </ul>
        </div>
        <p v-if="error" class="text-destructive">{{ error }}</p>
        <MoveBibDialog :open="!!moving" :api="api" :file-id="moving" @update:open="(o) => !o && (moving = null)" @moved="done" />
    </div>
</template>
