<script setup lang="ts">
/**
 * The Claims area's narrowing below the group bar: the checker's status (with counts) and the file.
 * `statuses: false` leaves only the file (the "Citations without claim" list has no checker status).
 * reka's Select has no empty value, so "any" is a value of its own (`ALL`).
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Select, SelectContent, SelectItem, SelectSeparator, SelectTrigger, SelectValue } from "@/components/ui/select";
import { checkerCounts, type ClaimRefine } from "@/lib/annotations/claimFilters";
import { CLAIM_STATUSES, type ClaimStatus, type VerifyItem } from "@/lib/annotations/types";

const props = withDefaults(defineProps<{
    /** The items the counts are over (the group switch's scope). */
    items: readonly VerifyItem[];
    files: readonly { id: string; path: string }[];
    statuses?: boolean;
}>(), { statuses: true });
const refine = defineModel<ClaimRefine>({ required: true });
const { t } = useI18n();
const ALL = "*";
const counts = computed(() => checkerCounts(props.items));
const claims = computed(() => props.items.filter((i) => i.type === "claim").length);
const status = computed({
    get: () => refine.value.status ?? ALL,
    set: (v: string) => (refine.value = { ...refine.value, status: v === ALL ? null : (v as ClaimStatus) }),
});
const file = computed({
    get: () => refine.value.file ?? ALL,
    set: (v: string) => (refine.value = { ...refine.value, file: v === ALL ? null : v }),
});
/** The trigger's label is rendered here: reka's SelectValue keeps the item text of its first render. */
const statusLabel = computed(() => {
    const s = refine.value.status;
    return s ? `${t("annotations.claims.checkerStatus", { status: t(`annotations.status.${s}`) })} (${counts.value[s]})` : t("annotations.claims.anyStatus");
});
const fileLabel = computed(() => props.files.find((f) => f.id === refine.value.file)?.path ?? t("annotations.common.allFiles"));
const TRIGGER = "h-7 min-w-0 max-w-72 flex-1 basis-0 text-xs";
</script>

<template>
    <div class="flex h-9 shrink-0 items-center gap-1 border-b border-border px-2" data-claims-refine>
        <Select v-if="statuses" v-model="status">
            <SelectTrigger size="xs" :class="TRIGGER" :aria-label="t('annotations.claims.filterStatus')" data-claims-status-filter>
                <SelectValue>{{ statusLabel }}</SelectValue>
            </SelectTrigger>
            <SelectContent>
                <SelectItem :value="ALL" class="text-xs">{{ t("annotations.claims.anyStatus") }} ({{ claims }})</SelectItem>
                <SelectSeparator />
                <SelectItem v-for="s in CLAIM_STATUSES" :key="s" :value="s" class="text-xs">{{ t(`annotations.status.${s}`) }} ({{ counts[s] }})</SelectItem>
            </SelectContent>
        </Select>
        <Select v-model="file">
            <SelectTrigger size="xs" :class="TRIGGER" :aria-label="t('annotations.claims.filterFile')" data-claims-file-filter>
                <SelectValue :class="refine.file && 'font-mono'">{{ fileLabel }}</SelectValue>
            </SelectTrigger>
            <SelectContent>
                <SelectItem :value="ALL" class="text-xs">{{ t("annotations.common.allFiles") }}</SelectItem>
                <SelectSeparator v-if="files.length" />
                <SelectItem v-for="f in files" :key="f.id" :value="f.id" class="font-mono text-xs">{{ f.path }}</SelectItem>
            </SelectContent>
        </Select>
    </div>
</template>
