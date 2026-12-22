<script setup lang="ts">
/**
 * *Move to Literature* on a project's own .bib file (docs/guide/writing-references.md): the file's papers
 * become project papers under the keys the text cites. Taking them out of the file needs the documents
 * to load sqa-refs.bib; when they do not yet, the dialog asks, with nothing chosen for the user. Declining
 * copies the papers and leaves every file as it is.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { errorText } from "@/lib/api";
import type { RelatedApi } from "@/lib/relatedApi";
import type { BibMovePlan, BibMoveResult } from "@/types";
import { preselected } from "./bibtexEntry";
import BibtexEntryTable from "./BibtexEntryTable.vue";

const props = defineProps<{ api: RelatedApi; fileId: string | null }>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ moved: [result: BibMoveResult] }>();
const { t } = useI18n();

const plan = ref<BibMovePlan | null>(null);
const selected = ref<Set<string>>(new Set());
/** The answer to "add sqa-refs to the bibliography?"; empty until the user gives one. */
const answer = ref<"" | "add" | "copy">("");
const result = ref<BibMoveResult | null>(null);
const error = ref<string | null>(null);
const busy = ref(false);

const places = computed(() => (plan.value?.loads ?? []).filter((l) => !l.managed).map((l) => t("collections.move.place", { path: l.path, line: l.line })).join(", "));
const loaded = computed(() => !!plan.value?.loads.length);
const ready = computed(() => selected.value.size > 0 && (!plan.value?.asks || answer.value !== ""));
const keptReasons = computed(() => (result.value?.kept ?? []).map((k) => ({ ...k, text: t(`collections.move.kept.${k.reason}`) })));

watch(() => [open.value, props.fileId] as const, async ([on, fileId]) => {
    if (!on || !fileId) return;
    plan.value = result.value = error.value = null;
    answer.value = "";
    try {
        plan.value = await props.api.bibMovePlan(fileId);
        selected.value = preselected(plan.value.rows);
    } catch (err) {
        error.value = errorText(err);
    }
}, { immediate: true });

async function move() {
    if (!props.fileId) return;
    busy.value = true;
    error.value = null;
    try {
        result.value = await props.api.bibMove(props.fileId, [...selected.value], answer.value === "add");
        emit("moved", result.value);
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="sm:max-w-3xl" data-move-bib>
            <DialogHeader>
                <DialogTitle>{{ t("collections.move.title") }}</DialogTitle>
                <DialogDescription>{{ t("collections.move.hint", { path: plan?.path ?? ".bib" }) }}</DialogDescription>
            </DialogHeader>
            <div v-if="result" class="space-y-2 text-xs" data-move-bib-result>
                <p class="text-sm font-medium">{{ t("collections.move.done", { n: result.added }, result.added) }}</p>
                <p v-if="result.copied_only">{{ t("collections.move.copied", { path: plan?.path }) }}</p>
                <template v-else>
                    <p>{{ t("collections.move.left", { n: result.moved.length, path: plan?.path }, result.moved.length) }}</p>
                    <p v-if="result.emptied">{{ t("collections.move.emptied", { path: plan?.path }) }}</p>
                </template>
                <ul v-if="keptReasons.length" class="space-y-0.5 rounded-md bg-muted px-3 py-2">
                    <li v-for="k in keptReasons" :key="k.key"><span class="font-mono">{{ k.key }}</span>: {{ k.text }}</li>
                </ul>
            </div>
            <p v-else-if="!plan && !error" class="text-xs text-muted-foreground">{{ t("shell.common.loading") }}</p>
            <template v-else-if="plan">
                <BibtexEntryTable v-model:selected="selected" :rows="plan.rows" :problems="plan.problems" />
                <p v-if="!loaded" class="text-xs text-muted-foreground">{{ t("collections.move.notLoaded", { path: plan.path }) }}</p>
                <div v-else-if="plan.asks" class="space-y-2 rounded-md bg-muted px-3 py-2 text-xs" data-move-bib-ask>
                    <p class="font-medium">{{ t("collections.move.ask", { places }) }}</p>
                    <RadioGroup v-model="answer" class="gap-2">
                        <label class="flex items-start gap-2"><RadioGroupItem value="add" class="mt-px" data-move-bib-add /><span>{{ t("collections.move.add", { path: plan.path }) }}</span></label>
                        <label class="flex items-start gap-2"><RadioGroupItem value="copy" class="mt-px" data-move-bib-copy /><span>{{ t("collections.move.copy", { path: plan.path }) }}</span></label>
                    </RadioGroup>
                </div>
            </template>
            <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
            <DialogFooter>
                <Button variant="outline" @click="open = false">{{ result ? t("shell.common.close") : t("shell.common.cancel") }}</Button>
                <Button v-if="!result" :disabled="busy || !ready" data-move-bib-run @click="move">{{ t("collections.move.run", { n: selected.size }, selected.size) }}</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>
</template>
