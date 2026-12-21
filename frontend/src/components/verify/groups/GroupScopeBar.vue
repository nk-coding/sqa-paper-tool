<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { ListTree, Settings2 } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectSeparator, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ALL_GROUPS, scopeLabel, UNGROUPED } from "@/lib/annotations/groups";
import type { ReportFormat } from "@/lib/annotations/types";
import ReportMenu from "./ReportMenu.vue";
import type { useValidationGroups } from "./useValidationGroups";

/**
 * The Verify queue's group bar (as high as the sentence pane's bar): the group switch (all, one
 * group, ungrouped), "group by group", "Groups…" (editors) and the report of what the switch shows.
 * The default slot sits beside the switch, sharing the row with it (a wide queue column puts the
 * review state there, VerifyView). `half`: the switch takes exactly half the row, as the first of two
 * equal selects in a row below it (`gap-1`, same padding) does, so the seams of both rows line up; the
 * slot then starts 4 px after it (`ml-0.5` + the bar's 2 px gap) and the icons take from its end.
 */
const props = defineProps<{ vg: ReturnType<typeof useValidationGroups>; half?: boolean }>();
const scope = defineModel<string>("scope", { required: true });
const byGroup = defineModel<boolean>("byGroup", { required: true });
const emit = defineEmits<{ manage: []; export: [format: ReportFormat] }>();
const { t } = useI18n();
const scoped = computed(() => props.vg.store.byId(scope.value));
/** Half the content box less half the 4 px gap of the row below (QueueFilters). */
const HALF = "w-[calc((100%-0.25rem)/2)] flex-none";
const exportHint = computed(() => (scoped.value ? `${t("annotations.groups.export")}: ${scoped.value.name}` : t("annotations.groups.exportAll")));
</script>

<template>
    <div class="flex h-9 shrink-0 items-center gap-0.5 bg-panel-header px-2" data-verify-groups-bar>
        <Select v-model="scope">
            <SelectTrigger size="xs" class="min-w-0 text-xs" :class="half ? HALF : 'flex-1 basis-0'" :aria-label="t('annotations.groups.filter')" data-verify-group-scope><SelectValue>{{ scopeLabel(scope, vg.store.groups, t) }}</SelectValue></SelectTrigger>
            <SelectContent>
                <SelectItem :value="ALL_GROUPS" class="text-xs">{{ t("annotations.groups.all") }}</SelectItem>
                <SelectSeparator v-if="vg.store.groups.length" />
                <SelectItem v-for="g in vg.store.groups" :key="g.id" :value="g.id" class="text-xs">{{ g.name }} ({{ g.progress.verified }}/{{ g.progress.total }})</SelectItem>
                <SelectSeparator />
                <SelectItem :value="UNGROUPED" class="text-xs">{{ t("annotations.groups.ungrouped") }}</SelectItem>
            </SelectContent>
        </Select>
        <slot />
        <TooltipButton variant="ghost" size="icon-xs" :aria-pressed="byGroup" :class="byGroup && 'bg-accent'" :tooltip="t('annotations.groups.byGroup')" data-verify-by-group @click="byGroup = !byGroup"><ListTree /></TooltipButton>
        <TooltipButton v-if="vg.canManage.value" variant="ghost" size="icon-xs" :tooltip="t('annotations.groups.manage')" data-verify-manage-groups @click="emit('manage')"><Settings2 /></TooltipButton>
        <ReportMenu v-if="vg.canExport.value && vg.store.groups.length" :tooltip="exportHint" @export="(f) => emit('export', f)" />
    </div>
</template>
