<script setup lang="ts">
/**
 * The Claims area's filter column above the queue (docs/guide/verifying-claims.md), read top-down
 * under the group bar: the review state (with counts), the checker (a status, or that it disagrees)
 * and the file. Whatever narrows the list beyond the review state shows as a chip (the group, the
 * checker, the file) that removes itself, with Reset for all of them. `statuses: false` (the
 * "Citations without claim" list) leaves only the file. reka's Select has no empty value, so "any"
 * is a value of its own (`ALL`).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { X } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectSeparator, SelectTrigger, SelectValue } from "@/components/ui/select";
import { CHECKER_FILTERS, checkerCounts, type CheckerFilter, type ClaimRefine } from "@/lib/annotations/claimFilters";
import { ALL_GROUPS } from "@/lib/annotations/groups";
import type { QueueFilter, VerifyItem } from "@/lib/annotations/types";
import ReviewStateSelect from "./ReviewStateSelect.vue";

const props = withDefaults(defineProps<{
    /** The items the checker counts are over (the group switch's scope). */
    items: readonly VerifyItem[];
    files: readonly { id: string; path: string }[];
    /** The review state's counts (over the group and the narrowing). */
    counts?: Partial<Record<QueueFilter, number>> | null;
    /** The group switch's choice by name, for its chip (null: every group). */
    groupName?: string | null;
    statuses?: boolean;
    /** The review state is shown here (false: a wide column shows it in the group bar's row). */
    reviewState?: boolean;
}>(), { counts: null, groupName: null, statuses: true, reviewState: true });
const refine = defineModel<ClaimRefine>({ required: true });
const filter = defineModel<QueueFilter>("filter", { default: "open" });
const scope = defineModel<string>("scope", { default: ALL_GROUPS });
const { t } = useI18n();
const ALL = "*";
const checker = computed(() => checkerCounts(props.items));
const claims = computed(() => props.items.filter((i) => i.type === "claim").length);
const status = computed({
    get: () => refine.value.status ?? ALL,
    set: (v: string) => (refine.value = { ...refine.value, status: v === ALL ? null : (v as CheckerFilter) }),
});
const file = computed({
    get: () => refine.value.file ?? ALL,
    set: (v: string) => (refine.value = { ...refine.value, file: v === ALL ? null : v }),
});
const statusName = (s: CheckerFilter) => (s === "disagrees" ? t("annotations.claims.checkerDisagrees") : t("annotations.claims.checkerStatus", { status: t(`annotations.status.${s}`) }));
/** The trigger's label is rendered here: reka's SelectValue keeps the item text of its first render. */
const statusLabel = computed(() => (refine.value.status ? statusName(refine.value.status) : t("annotations.claims.anyStatus")));
const fileLabel = computed(() => props.files.find((f) => f.id === refine.value.file)?.path ?? t("annotations.common.allFiles"));

interface Chip { key: string; label: string; mono?: boolean; clear: () => void }
const chips = computed<Chip[]>(() => [
    ...(props.statuses && scope.value !== ALL_GROUPS && props.groupName ? [{ key: "group", label: props.groupName, clear: () => (scope.value = ALL_GROUPS) }] : []),
    ...(props.statuses && refine.value.status ? [{ key: "checker", label: statusLabel.value, clear: () => (status.value = ALL) }] : []),
    ...(refine.value.file ? [{ key: "file", label: fileLabel.value, mono: true, clear: () => (file.value = ALL) }] : []),
]);
function reset() {
    if (props.statuses) scope.value = ALL_GROUPS;
    refine.value = { status: null, file: null };
}
const TRIGGER = "h-7 min-w-0 flex-1 basis-0 text-xs";
</script>

<template>
    <div class="flex shrink-0 flex-col gap-1.5 border-b border-border px-2 py-1.5" data-claims-refine>
        <ReviewStateSelect v-if="statuses && reviewState" v-model="filter" :counts="counts" trigger-class="w-full" />
        <div class="flex items-center gap-1">
            <Select v-if="statuses" v-model="status">
                <SelectTrigger size="xs" :class="TRIGGER" :aria-label="t('annotations.claims.filterStatus')" data-claims-status-filter>
                    <SelectValue class="min-w-0"><span class="truncate">{{ statusLabel }}</span></SelectValue>
                </SelectTrigger>
                <SelectContent>
                    <SelectItem :value="ALL" class="text-xs">{{ t("annotations.claims.anyStatus") }} ({{ claims }})</SelectItem>
                    <SelectSeparator />
                    <SelectItem v-for="s in CHECKER_FILTERS" :key="s" :value="s" class="text-xs" :data-claims-status="s">
                        {{ s === "disagrees" ? t("annotations.claims.checkerDisagrees") : t(`annotations.status.${s}`) }} ({{ checker[s] }})
                    </SelectItem>
                </SelectContent>
            </Select>
            <Select v-model="file">
                <SelectTrigger size="xs" :class="TRIGGER" :aria-label="t('annotations.claims.filterFile')" data-claims-file-filter>
                    <SelectValue class="min-w-0" :class="refine.file && 'font-mono'"><span class="truncate">{{ fileLabel }}</span></SelectValue>
                </SelectTrigger>
                <SelectContent>
                    <SelectItem :value="ALL" class="text-xs">{{ t("annotations.common.allFiles") }}</SelectItem>
                    <SelectSeparator v-if="files.length" />
                    <SelectItem v-for="f in files" :key="f.id" :value="f.id" class="font-mono text-xs">{{ f.path }}</SelectItem>
                </SelectContent>
            </Select>
        </div>
        <div v-if="chips.length" class="flex flex-wrap items-center gap-1" data-claims-chips>
            <button
                v-for="c in chips"
                :key="c.key"
                type="button"
                class="inline-flex h-6 max-w-full items-center gap-1 rounded-full bg-accent px-2 text-[11px] hover:bg-accent/70 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
                :aria-label="t('annotations.claims.removeFilter', { name: c.label })"
                :data-claims-chip="c.key"
                @click="c.clear()"
            >
                <X class="size-3 shrink-0" /><span class="truncate" :class="c.mono && 'font-mono'">{{ c.label }}</span>
            </button>
            <Button size="xs" variant="ghost" class="h-6 px-1.5 text-[11px]" data-claims-reset @click="reset">{{ t("annotations.claims.resetFilters") }}</Button>
        </div>
    </div>
</template>
