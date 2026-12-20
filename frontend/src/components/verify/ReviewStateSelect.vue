<script setup lang="ts">
/**
 * The Claims area's review state: one select whose choices keep their counts ("To verify 15"). It
 * sits in the filter column above the queue (QueueFilters); the phone shows it above its list, with
 * "Checker disagrees" among the choices (`VERIFY_FILTERS`), as it has no checker select.
 * "Citations without claim" is not a choice (it lists cite sites, not queue items): the top bar's
 * toggle sets it, and the select then names it.
 */
import { useI18n } from "vue-i18n";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { REVIEW_FILTERS, type QueueFilter } from "@/lib/annotations/types";

withDefaults(defineProps<{
    counts: Partial<Record<QueueFilter, number>> | null;
    filters?: readonly QueueFilter[];
    /** Classes of the trigger (reka's Select root renders no element of its own). */
    triggerClass?: string;
}>(), { filters: () => REVIEW_FILTERS, triggerClass: "min-w-36" });
const filter = defineModel<QueueFilter>({ required: true });
const { t } = useI18n();
</script>

<template>
    <Select v-model="filter">
        <SelectTrigger size="xs" class="h-7 text-xs" :class="triggerClass" :aria-label="t('annotations.verify.filterLabel')" data-verify-filter-select>
            <SelectValue>{{ t(`annotations.verify.filter.${filter}`) }} <span class="text-muted-foreground tabular-nums">{{ counts?.[filter] ?? 0 }}</span></SelectValue>
        </SelectTrigger>
        <SelectContent>
            <SelectItem v-for="f in filters" :key="f" :value="f" class="text-xs" :data-verify-filter="f">
                {{ t(`annotations.verify.filter.${f}`) }} <span class="text-muted-foreground tabular-nums">{{ counts?.[f] ?? 0 }}</span>
            </SelectItem>
        </SelectContent>
    </Select>
</template>
