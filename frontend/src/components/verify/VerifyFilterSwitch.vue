<script setup lang="ts">
/**
 * The Claims area's filter in the top bar: one tab per filter with its count, or — `compact`, a narrow
 * bar — one select with the same choices, so no filter is cut off. "Citations without claim" is not a
 * tab (it lists cite sites, not queue items): the desktop's toggle beside the switch sets it, and the
 * switch then names it (no tab selected).
 */
import { useI18n } from "vue-i18n";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { VERIFY_FILTERS, type QueueFilter } from "@/lib/annotations/types";

defineProps<{ counts: Partial<Record<QueueFilter, number>> | null; compact?: boolean }>();
const filter = defineModel<QueueFilter>({ required: true });
const { t } = useI18n();
</script>

<template>
    <Select v-if="compact" v-model="filter">
        <SelectTrigger size="xs" class="h-7 min-w-36 text-xs" :aria-label="t('annotations.verify.filterLabel')" data-verify-filter-select>
            <SelectValue>{{ t(`annotations.verify.filter.${filter}`) }} <span class="text-muted-foreground tabular-nums">{{ counts?.[filter] ?? 0 }}</span></SelectValue>
        </SelectTrigger>
        <SelectContent>
            <SelectItem v-for="f in VERIFY_FILTERS" :key="f" :value="f" class="text-xs">
                {{ t(`annotations.verify.filter.${f}`) }} <span class="text-muted-foreground tabular-nums">{{ counts?.[f] ?? 0 }}</span>
            </SelectItem>
        </SelectContent>
    </Select>
    <Tabs v-else v-model="filter">
        <TabsList class="h-7 justify-start">
            <TabsTrigger v-for="f in VERIFY_FILTERS" :key="f" :value="f" class="text-xs" :data-verify-filter="f">
                {{ t(`annotations.verify.filter.${f}`) }}<span class="ml-1 text-muted-foreground tabular-nums">{{ counts?.[f] ?? 0 }}</span>
            </TabsTrigger>
        </TabsList>
    </Tabs>
</template>
