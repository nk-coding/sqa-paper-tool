<script setup lang="ts">
/**
 * The entries of a .bib as the import and *Move to Literature* list them: ticked ones are taken, with
 * how each matches the project's papers and whether its PDF is there. Entries that are no paper
 * (websites, software) say so. Below, what the file's reader could not take as written.
 */
import { useI18n } from "vue-i18n";
import { Checkbox } from "@/components/ui/checkbox";
import type { BibtexPreviewRow, BibtexProblem } from "@/types";

defineProps<{ rows: BibtexPreviewRow[]; problems: BibtexProblem[] }>();
const selected = defineModel<Set<string>>("selected", { required: true });
const { t } = useI18n();

function toggle(key: string, on: boolean | "indeterminate") {
    const next = new Set(selected.value);
    if (on === true) next.add(key);
    else next.delete(key);
    selected.value = next;
}
const tone: Record<string, string> = {
    existing: "bg-house-in/15 text-house-in",
    new: "bg-primary/10 text-primary",
    ambiguous: "bg-accent-amber/15 text-accent-amber",
    other: "bg-muted text-muted-foreground",
};
const kind = (r: BibtexPreviewRow) => (r.other && r.match !== "existing" ? "other" : r.match);
</script>

<template>
    <div class="space-y-3">
        <div class="max-h-96 overflow-auto rounded-md border">
            <table class="w-full text-xs">
                <tbody class="divide-y">
                    <tr v-for="r in rows" :key="r.key" :data-bibtex-row="r.key">
                        <td class="w-8 px-2 py-1.5"><Checkbox :model-value="selected.has(r.key)" :aria-label="r.key" @update:model-value="(v) => toggle(r.key, v)" /></td>
                        <td class="px-2 py-1.5 font-mono">{{ r.key }}</td>
                        <td class="px-2 py-1.5">
                            <p class="line-clamp-1">{{ r.title }}</p>
                            <p class="font-mono text-[11px] text-muted-foreground">{{ r.identifier }}</p>
                        </td>
                        <td class="px-2 py-1.5"><span class="rounded-md px-1.5 py-0.5 text-[11px] whitespace-nowrap" :class="tone[kind(r)]">{{ t(`collections.bibtex.match.${kind(r)}`) }}</span></td>
                        <td class="px-2 py-1.5 text-[11px] text-muted-foreground">{{ r.has_pdf ? t("collections.bibtex.hasPdf") : t("collections.bibtex.needsPdf") }}</td>
                    </tr>
                </tbody>
            </table>
        </div>
        <div v-if="problems.length" class="space-y-1 rounded-md bg-accent-amber/15 px-3 py-2 text-xs" data-bibtex-problems>
            <p class="font-medium">{{ t("collections.bibtex.problems", { n: problems.length }, problems.length) }}</p>
            <ul class="max-h-32 space-y-0.5 overflow-auto">
                <li v-for="(p, i) in problems" :key="i">{{ t(`collections.bibtex.problem.${p.code}`, { key: p.key ?? "?", line: p.line, detail: p.detail }) }}</li>
            </ul>
        </div>
    </div>
</template>
