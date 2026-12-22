<script setup lang="ts">
/**
 * The "…" of a fitting bar: the menu forms of the items that left the bar for lack of room, then the
 * default slot: entries that always live in the menu (with them "…" is always there, one per bar).
 * `small`: for a panel head of `icon-xs` buttons. Attributes go on the button.
 */
import { useI18n } from "vue-i18n";
import { Ellipsis } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { injectBar } from "./fittingBar";

defineOptions({ inheritAttrs: false });
defineProps<{ small?: boolean }>();
const { t } = useI18n();
const bar = injectBar();
/** Renders a slot of another component (the item's `#menu`). */
const Render = (p: { render: () => unknown }) => p.render();
Render.props = ["render"];
</script>

<template>
    <DropdownMenu v-if="bar && (bar.overflow.value.length || $slots.default)">
        <DropdownMenuTrigger as-child>
            <TooltipButton variant="ghost" :size="small ? 'icon-xs' : 'icon-sm'" class="shrink-0" :class="!small && 'size-7'" side="bottom" :tooltip="t('shell.bar.more')" data-bar-more v-bind="$attrs">
                <Ellipsis :class="!small && 'size-4'" />
            </TooltipButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="min-w-48">
            <Render v-for="e in bar.overflow.value" :key="e.id" :render="e.menu" />
            <DropdownMenuSeparator v-if="bar.overflow.value.length && $slots.default" />
            <slot />
        </DropdownMenuContent>
    </DropdownMenu>
</template>
