<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Check, ChevronDown, Layers, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import SignoffPill from "@/components/verify/groups/SignoffPill.vue";
import { reviewMargin } from "@/lib/annotations/margin";
import type { ValidationGroup } from "@/lib/annotations/types";

/** The margin's validation-group filter (a bar under its header): one menu of every group with its
 *  progress and sign-off. Picking a group shows only its claims (`reviewMargin.group`); the bar then
 *  names it with its progress, and × (or "All groups") shows everything again. Groups only filter
 *  claims, so the bar shows only while the claims chip is on. */
const props = defineProps<{ groups: readonly ValidationGroup[] }>();
const { t } = useI18n();
const active = computed(() => props.groups.find((g) => g.id === reviewMargin.group) ?? null);
/** A group lists claims, so picking one shows the claims chip too. */
const pick = (id: string | null) => {
    reviewMargin.group = id;
    if (id) reviewMargin.reveal("claim");
};
</script>

<template>
    <div v-if="groups.length && reviewMargin.filter.includes('claim')" class="flex h-8 shrink-0 items-center gap-0.5 border-b border-border bg-panel-header px-1.5" data-margin-groups>
        <DropdownMenu>
            <DropdownMenuTrigger as-child>
                <button
                    type="button"
                    class="inline-flex h-6 min-w-0 flex-1 items-center gap-1 rounded-md px-1.5 text-left text-[11px] tabular-nums hover:bg-accent/50"
                    :class="active ? 'bg-background font-medium text-foreground shadow-xs' : 'text-muted-foreground hover:text-foreground'"
                    :aria-label="t('annotations.groups.filter')"
                    data-margin-group-filter
                >
                    <Layers class="size-3 shrink-0" aria-hidden="true" />
                    <span class="min-w-0 truncate">{{ active?.name ?? t("annotations.groups.all") }}</span>
                    <span v-if="active" class="shrink-0 text-muted-foreground">{{ active.progress.verified }}/{{ active.progress.total }}</span>
                    <SignoffPill v-if="active && active.signoff.status !== 'none'" :status="active.signoff.status" compact class="shrink-0 px-0.5 py-0" />
                    <ChevronDown class="ml-auto size-3 shrink-0 text-muted-foreground" aria-hidden="true" />
                </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" class="max-w-80 min-w-(--reka-dropdown-menu-trigger-width)">
                <DropdownMenuItem class="text-xs" @select="pick(null)">
                    <span class="flex-1">{{ t("annotations.groups.all") }}</span>
                    <Check class="size-3.5" :class="active ? 'opacity-0' : 'opacity-100'" />
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem v-for="g in groups" :key="g.id" class="text-xs" :data-margin-group="g.id" @select="pick(g.id)">
                    <span class="min-w-0 flex-1 truncate">{{ g.name }}</span>
                    <span class="shrink-0 text-muted-foreground tabular-nums">{{ g.progress.verified }}/{{ g.progress.total }}</span>
                    <SignoffPill :status="g.signoff.status" compact class="shrink-0" />
                    <Check class="size-3.5 shrink-0" :class="active?.id === g.id ? 'opacity-100' : 'opacity-0'" />
                </DropdownMenuItem>
            </DropdownMenuContent>
        </DropdownMenu>
        <TooltipButton v-if="active" variant="ghost" size="icon-xs" class="size-5" side="bottom" align="end" :tooltip="t('annotations.groups.showAll')" data-margin-group-clear @click="pick(null)"><X /></TooltipButton>
    </div>
</template>
