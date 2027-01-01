<script setup lang="ts">
/**
 * The line under the PDF's bar while it shows the preview with suggestions: how many are applied, which
 * are left out or carry no mark (each opens in the Review panel), the switch for the marks, and, when
 * LaTeX stumbles over the applied text, its first error with the suggestion on that line.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { LoaderCircle, TriangleAlert } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Switch } from "@/components/ui/switch";
import { culpritOf, type SkipReason, type SuggestionPreview } from "@/lib/suggestionPreview";

const props = defineProps<{
    latest: SuggestionPreview | null;
    loading: boolean;
    error: string | null;
    /** Applied suggestions without a mark in the PDF (ids); null while that is not known. */
    unmarked: readonly string[] | null;
    /** What a suggestion is listed as. */
    nameOf: (id: string) => string;
}>();
const marks = defineModel<boolean>("marks", { required: true });
const emit = defineEmits<{ open: [suggestionId: string] }>();
const { t } = useI18n();

const REASON: Record<SkipReason, string> = { stale: "editor.preview.stale", overlap: "editor.preview.overlap", read_only: "editor.preview.readOnly" };
const problem = computed(() => props.latest?.errors[0] ?? null);
const culprit = computed(() => (props.latest && problem.value ? culpritOf(props.latest, problem.value) : null));
const place = computed(() => (problem.value?.file ? `${problem.value.file}${problem.value.line ? `:${problem.value.line}` : ""}` : ""));
const lists = computed(() => [
    { key: "skipped", title: t("editor.preview.leftOutTitle"), rows: (props.latest?.skipped ?? []).map((s) => ({ id: s.id, why: t(REASON[s.reason]) })) },
    { key: "unmarked", title: t("editor.preview.unmarkedTitle"), rows: marks.value ? (props.unmarked ?? []).map((id) => ({ id, why: "" })) : [] },
].filter((l) => l.rows.length));
</script>

<template>
    <div class="shrink-0 bg-tab-band px-3 text-xs text-muted-foreground" data-testid="pdf-preview-bar">
        <div class="flex h-8 items-center gap-3 whitespace-nowrap">
            <span v-if="latest" class="min-w-0 truncate" data-preview-applied>{{ t("editor.preview.applied", { n: latest.changes.length }, latest.changes.length) }}</span>
            <Popover v-for="l in lists" :key="l.key">
                <PopoverTrigger as-child>
                    <Button variant="link" size="xs" class="h-auto p-0" :data-preview-list="l.key">{{ t(`editor.preview.${l.key}`, { n: l.rows.length }) }}</Button>
                </PopoverTrigger>
                <PopoverContent align="start" class="w-80 p-2 text-xs">
                    <p class="px-2 pb-1 text-muted-foreground">{{ l.title }}</p>
                    <ul class="max-h-64 overflow-auto">
                        <li v-for="r in l.rows" :key="r.id">
                            <button type="button" class="w-full rounded px-2 py-1 text-left hover:bg-accent" @click="emit('open', r.id)">
                                <span class="line-clamp-2 break-words">{{ nameOf(r.id) }}</span>
                                <span v-if="r.why" class="text-muted-foreground">{{ r.why }}</span>
                            </button>
                        </li>
                    </ul>
                </PopoverContent>
            </Popover>
            <span v-if="loading" class="flex min-w-0 items-center gap-1.5" data-preview-loading>
                <LoaderCircle class="size-3.5 shrink-0 animate-spin" /><span class="truncate">{{ t("editor.preview.preparing") }}</span>
            </span>
            <label class="ml-auto flex items-center gap-2"><span class="truncate">{{ t("editor.preview.marks") }}</span><Switch v-model="marks" data-preview-marks /></label>
        </div>
        <div v-if="error || problem" class="flex items-start gap-2 pb-2 text-foreground" role="alert" data-preview-problem>
            <TriangleAlert class="mt-0.5 size-3.5 shrink-0 text-destructive" />
            <p v-if="error" class="min-w-0 break-words">{{ t("editor.preview.failed", { detail: error }) }}</p>
            <p v-else-if="problem" class="min-w-0 break-words">
                {{ latest?.pdf_url ? t("editor.preview.errors") : t("editor.preview.noPdf") }}
                {{ problem.message }} <span v-if="place" class="text-muted-foreground">{{ place }}</span>
                <Button v-if="culprit" variant="link" size="xs" class="ml-1 h-auto p-0" @click="emit('open', culprit.id)">{{ t("editor.preview.culprit") }}</Button>
            </p>
        </div>
    </div>
</template>
