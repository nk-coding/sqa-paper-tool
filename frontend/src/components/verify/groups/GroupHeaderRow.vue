<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronDown, ChevronRight, ShieldCheck } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { personName } from "@/lib/annotations/display";
import { progressPct } from "@/lib/annotations/groups";
import { formatDateTime } from "@/lib/format";
import type { GroupProgress, ReportFormat, ValidationGroup } from "@/lib/annotations/types";
import ProgressPill from "./ProgressPill.vue";
import ReportMenu from "./ReportMenu.vue";
import SignoffPill from "./SignoffPill.vue";

/**
 * A group's header row in the Verify queue ("group by group"), as high as a claim row: name and the
 * number of listed claims, the group's progress bar and pills, its sign-off. Enter, Space or a
 * click folds it; hover actions (Sign off for those who may, Export) overlay its end; the others
 * read the sign-off from the spelled-out pill (who and when in its tooltip). `group` null: "Ungrouped".
 * On the panel-header band the track and pill take their tone from the foreground (`--muted` is
 * nearly the band's colour); "Ungrouped" with no claim (only unsupported statements) shows no 0/0.
 */
const props = defineProps<{
    group: ValidationGroup | null;
    ungrouped: GroupProgress | null;
    count: number;
    collapsed: boolean;
    canExport: boolean;
    canSignOff: boolean;
}>();
const emit = defineEmits<{ toggle: []; signoff: []; export: [format: ReportFormat] }>();
const { t, locale } = useI18n();
const progress = computed(() => props.group?.progress ?? props.ungrouped);
/** The sign-off in words: its state, and who signed off when. */
const signoffHint = computed(() => {
    const s = props.group?.signoff;
    if (!s) return "";
    const state = t(`annotations.groups.signoff.status.${s.status}`);
    const o = s.original;
    if (s.status === "none" && o?.at) {
        return `${state} · ${t("annotations.groups.signoff.original", { name: personName(o.by) || "–", date: formatDateTime(o.at, locale.value) })}`;
    }
    return s.status === "none" ? state : `${state} · ${t("annotations.groups.signoff.by", { name: personName(s.by) || "–", date: formatDateTime(s.at, locale.value) })}`;
});
</script>

<template>
    <div class="group relative h-full" :data-group-header="group?.id ?? 'none'">
        <button
            type="button"
            class="row-focus flex h-full w-full flex-col justify-center gap-1 bg-panel-header px-3 text-left hover:bg-accent/50"
            data-row
            :aria-expanded="!collapsed"
            :aria-label="`${group?.name ?? t('annotations.groups.ungrouped')} · ${collapsed ? t('annotations.groups.expand') : t('annotations.groups.collapse')}`"
            @click="emit('toggle')"
        >
            <span class="flex min-w-0 items-center gap-1 text-xs font-medium">
                <component :is="collapsed ? ChevronRight : ChevronDown" class="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                <span class="min-w-0 truncate">{{ group?.name ?? t("annotations.groups.ungrouped") }}</span>
                <span class="shrink-0 text-[11px] font-normal text-muted-foreground tabular-nums">{{ count }}</span>
            </span>
            <span class="flex min-w-0 items-center gap-1.5 pl-4.5">
                <template v-if="progress?.total">
                    <span class="h-1 w-12 shrink-0 overflow-hidden rounded-full bg-foreground/12" aria-hidden="true">
                        <span class="block h-full rounded-full bg-house-in" :style="{ width: `${progressPct(progress)}%` }" />
                    </span>
                    <ProgressPill :progress="progress" />
                </template>
                <span v-else-if="!group && count" class="text-[11px] text-foreground/70">{{ t("annotations.groups.noClaims") }}</span>
                <Tooltip v-if="group">
                    <TooltipTrigger as-child>
                        <span class="inline-flex min-w-0"><SignoffPill :status="group.signoff.status" :compact="canSignOff" /></span>
                    </TooltipTrigger>
                    <TooltipContent>{{ signoffHint }}</TooltipContent>
                </Tooltip>
            </span>
        </button>
        <span
            v-if="group && (canSignOff || canExport)"
            class="pointer-events-none absolute top-1.5 right-2 z-10 hidden rounded-md bg-accent opacity-0 group-focus-within:flex group-hover:pointer-events-auto group-hover:flex group-hover:opacity-100 has-[:focus-visible]:opacity-100"
            data-row-actions
        >
            <TooltipButton v-if="canSignOff" variant="ghost" size="icon-xs" :tooltip="t('annotations.groups.signoff.action')" data-group-signoff @click.stop="emit('signoff')"><ShieldCheck /></TooltipButton>
            <ReportMenu v-if="canExport" :tooltip="t('annotations.groups.export')" @export="(f) => emit('export', f)" />
        </span>
    </div>
</template>
