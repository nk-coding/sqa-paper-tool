<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Check, ChevronDown, ChevronUp, Eye, EyeOff, PanelRightClose } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { MarginCounts } from "@/lib/annotations/margin";
import { ALL_MARGIN_KINDS, reviewMargin, showsAll, toggledFilter } from "@/lib/annotations/margin";
import type { MarginKind } from "@/lib/annotations/marginEntries";
import KindIcon from "./KindIcon.vue";

/** The margin's slim header: filter chips (all / comments / claims / suggestions; the kind chips toggle
 *  independently, comments and suggestions on by default), previous / next item with "n / total" of the
 *  listed items, resolved on/off, close. */
const props = defineProps<{ counts: MarginCounts; resolved: number; position: { n: number; total: number } }>();
const emit = defineEmits<{ step: [d: 1 | -1] }>();
const { t } = useI18n();

const CHIPS: { label: "comments" | "claims" | "suggestions"; kind: MarginKind; count: keyof MarginCounts }[] = [
    { label: "comments", kind: "thread", count: "comments" },
    { label: "claims", kind: "claim", count: "claims" },
    { label: "suggestions", kind: "suggestion", count: "suggestions" },
];
const total = () => props.counts.comments + props.counts.claims + props.counts.suggestions;
const on = (kind: MarginKind) => reviewMargin.filter.includes(kind);
const toggle = (kind: MarginKind) => (reviewMargin.filter = toggledFilter(reviewMargin.filter, kind));
const showAll = () => (reviewMargin.filter = ALL_MARGIN_KINDS);
/** The narrow margin's single filter menu: the kinds shown now (icons, or "All") and their count. */
const shown = () => CHIPS.filter((c) => on(c.kind));
const shownCount = () => shown().reduce((n, c) => n + props.counts[c.count], 0);
/** No display utility here: the menu trigger's `hidden` must not lose to it in the stylesheet's order. */
const chip = (pressed: boolean) =>
    ["h-6 items-center gap-1 rounded-md px-1.5 text-[11px] tabular-nums", pressed ? "bg-background font-medium text-foreground shadow-xs" : "text-muted-foreground hover:text-foreground"];
</script>

<template>
    <div class="@container/marginbar flex h-8 shrink-0 items-center gap-0.5 border-b border-border bg-panel-header px-1.5" role="toolbar" :aria-label="t('annotations.margin.title')">
        <!-- Wide: one chip per kind. Narrow (< 18rem): the chips fold into one filter menu, so nothing is
             cut off and previous / next, resolved and close keep their place. -->
        <span class="flex min-w-0 items-center gap-0.5 @max-[18rem]/marginbar:hidden" data-margin-chips>
            <button type="button" class="inline-flex" :class="chip(showsAll(reviewMargin.filter))" :aria-pressed="showsAll(reviewMargin.filter)" data-margin-all @click="showAll">
                {{ t("annotations.margin.all") }} <span class="text-muted-foreground @max-[17.5rem]/marginbar:hidden">{{ total() }}</span>
            </button>
            <Tooltip v-for="c in CHIPS" :key="c.kind">
                <TooltipTrigger as-child>
                    <button type="button" class="inline-flex" :class="chip(on(c.kind))" :aria-pressed="on(c.kind)" :aria-label="t(`annotations.margin.${c.label}`)" :data-margin-chip="c.kind" @click="toggle(c.kind)">
                        <KindIcon :kind="c.kind" />{{ counts[c.count] }}
                    </button>
                </TooltipTrigger>
                <TooltipContent>{{ t(`annotations.margin.${c.label}`) }}</TooltipContent>
            </Tooltip>
        </span>
        <DropdownMenu>
            <DropdownMenuTrigger as-child>
                <button type="button" :class="chip(true)" class="hidden @max-[18rem]/marginbar:inline-flex" :aria-label="t('annotations.margin.filterMenu')" data-margin-filter-menu>
                    <template v-if="showsAll(reviewMargin.filter)">{{ t("annotations.margin.all") }}</template>
                    <template v-else><KindIcon v-for="c in shown()" :key="c.kind" :kind="c.kind" /></template>
                    <span class="text-muted-foreground">{{ shownCount() }}</span><ChevronDown class="size-3 text-muted-foreground" />
                </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" class="min-w-40">
                <DropdownMenuItem class="text-xs" @select="showAll">
                    <span class="size-3.5" />
                    <span class="flex-1">{{ t("annotations.margin.all") }}</span>
                    <span class="text-muted-foreground tabular-nums">{{ total() }}</span>
                    <Check class="size-3.5" :class="showsAll(reviewMargin.filter) ? 'opacity-100' : 'opacity-0'" />
                </DropdownMenuItem>
                <DropdownMenuItem v-for="c in CHIPS" :key="c.kind" class="text-xs" @select.prevent="toggle(c.kind)">
                    <KindIcon :kind="c.kind" />
                    <span class="flex-1">{{ t(`annotations.margin.${c.label}`) }}</span>
                    <span class="text-muted-foreground tabular-nums">{{ counts[c.count] }}</span>
                    <Check class="size-3.5" :class="on(c.kind) ? 'opacity-100' : 'opacity-0'" />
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
