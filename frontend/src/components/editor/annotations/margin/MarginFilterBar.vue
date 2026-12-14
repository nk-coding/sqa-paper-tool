<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Check, ChevronDown, ChevronUp, Eye, EyeOff, PanelRightClose } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { MarginCounts, MarginFilter } from "@/lib/annotations/margin";
import { reviewMargin } from "@/lib/annotations/margin";
import type { MarginKind } from "@/lib/annotations/marginEntries";
import KindIcon from "./KindIcon.vue";

/** The margin's slim header: filter chips (all / comments / claims / suggestions), previous / next item
 *  with "n / total" of the listed items, resolved on/off, close. */
const props = defineProps<{ counts: MarginCounts; resolved: number; position: { n: number; total: number } }>();
const emit = defineEmits<{ step: [d: 1 | -1] }>();
const { t } = useI18n();

const CHIPS: { filter: Exclude<MarginFilter, "all">; kind: MarginKind; count: keyof MarginCounts }[] = [
    { filter: "comments", kind: "thread", count: "comments" },
    { filter: "claims", kind: "claim", count: "claims" },
    { filter: "suggestions", kind: "suggestion", count: "suggestions" },
];
const total = () => props.counts.comments + props.counts.claims + props.counts.suggestions;
/** The narrow margin's single filter menu: what is shown now (icon or "All") and its count. */
const current = () => CHIPS.find((c) => c.filter === reviewMargin.filter);
const shownCount = () => {
    const c = current();
    return c ? props.counts[c.count] : total();
};
const MENU: { filter: MarginFilter; kind: MarginKind | null; count: () => number }[] = [
    { filter: "all", kind: null, count: total },
    ...CHIPS.map((c) => ({ filter: c.filter, kind: c.kind, count: () => props.counts[c.count] })),
];
const chip = (on: boolean) =>
    ["inline-flex h-6 items-center gap-1 rounded-md px-1.5 text-[11px] tabular-nums", on ? "bg-background font-medium text-foreground shadow-xs" : "text-muted-foreground hover:text-foreground"];
</script>

<template>
    <div class="@container/marginbar flex h-8 shrink-0 items-center gap-0.5 border-b border-border bg-panel-header px-1.5" role="toolbar" :aria-label="t('annotations.margin.title')">
        <!-- Wide: one chip per kind. Narrow (< 18rem): the chips fold into one filter menu, so nothing is
             cut off and previous / next, resolved and close keep their place. -->
        <span class="flex min-w-0 items-center gap-0.5 @max-[18rem]/marginbar:hidden" data-margin-chips>
            <button type="button" :class="chip(reviewMargin.filter === 'all')" :aria-pressed="reviewMargin.filter === 'all'" @click="reviewMargin.filter = 'all'">
                {{ t("annotations.margin.all") }} <span class="text-muted-foreground @max-[17.5rem]/marginbar:hidden">{{ total() }}</span>
            </button>
            <Tooltip v-for="c in CHIPS" :key="c.filter">
                <TooltipTrigger as-child>
                    <button type="button" :class="chip(reviewMargin.filter === c.filter)" :aria-pressed="reviewMargin.filter === c.filter" :aria-label="t(`annotations.margin.${c.filter}`)" @click="reviewMargin.filter = c.filter">
                        <KindIcon :kind="c.kind" />{{ counts[c.count] }}
                    </button>
                </TooltipTrigger>
                <TooltipContent>{{ t(`annotations.margin.${c.filter}`) }}</TooltipContent>
            </Tooltip>
        </span>
        <DropdownMenu>
            <DropdownMenuTrigger as-child>
                <button type="button" :class="chip(true)" class="hidden @max-[18rem]/marginbar:inline-flex" :aria-label="t('annotations.margin.filterMenu')" data-margin-filter-menu>
                    <KindIcon v-if="current()" :kind="current()!.kind" /><template v-else>{{ t("annotations.margin.all") }}</template>
                    <span class="text-muted-foreground">{{ shownCount() }}</span><ChevronDown class="size-3 text-muted-foreground" />
                </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" class="min-w-40">
                <DropdownMenuItem v-for="m in MENU" :key="m.filter" class="text-xs" @select="reviewMargin.filter = m.filter">
                    <KindIcon v-if="m.kind" :kind="m.kind" /><span v-else class="size-3.5" />
                    <span class="flex-1">{{ t(`annotations.margin.${m.filter}`) }}</span>
                    <span class="text-muted-foreground tabular-nums">{{ m.count() }}</span>
                    <Check class="size-3.5" :class="reviewMargin.filter === m.filter ? 'opacity-100' : 'opacity-0'" />
                </DropdownMenuItem>
            </DropdownMenuContent>
        </DropdownMenu>
        <span class="ml-auto flex shrink-0 items-center pl-0.5" data-margin-nav>
            <TooltipButton variant="ghost" size="icon-xs" class="size-5" :disabled="!position.total" :tooltip="`${t('annotations.margin.prev')} (Shift+Alt+F9)`" data-margin-prev @click="emit('step', -1)"><ChevronUp /></TooltipButton>
            <span class="min-w-8 text-center text-[11px] text-muted-foreground tabular-nums @max-[19rem]/marginbar:hidden" data-margin-position>{{ position.n ? position.n : "–" }}/{{ position.total }}</span>
            <TooltipButton variant="ghost" size="icon-xs" class="size-5" :disabled="!position.total" :tooltip="`${t('annotations.margin.next')} (Alt+F9)`" data-margin-next @click="emit('step', 1)"><ChevronDown /></TooltipButton>
        </span>
        <!-- Extra actions of the margin's owner (track changes: review all). -->
        <slot />
        <TooltipButton
            variant="ghost"
            size="icon-xs"
            class="@max-[17.5rem]/marginbar:size-5"
            :aria-pressed="reviewMargin.showResolved"
            :tooltip="reviewMargin.showResolved ? t('annotations.margin.hideResolved') : t('annotations.margin.showResolved', { n: resolved })"
            @click="reviewMargin.showResolved = !reviewMargin.showResolved"
        >
            <Eye v-if="reviewMargin.showResolved" /><EyeOff v-else />
        </TooltipButton>
        <TooltipButton variant="ghost" size="icon-xs" class="@max-[17.5rem]/marginbar:size-5" side="bottom" align="end" :tooltip="t('annotations.margin.close')" @click="reviewMargin.setOpen(false)"><PanelRightClose /></TooltipButton>
    </div>
</template>
