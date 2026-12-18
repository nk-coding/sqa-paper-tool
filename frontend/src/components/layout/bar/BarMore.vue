<script setup lang="ts">
/** The "…" of a fitting bar: the menu forms of the items that left the bar for lack of room. */
import { useI18n } from "vue-i18n";
import { Ellipsis } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { injectBar } from "./fittingBar";

const { t } = useI18n();
const bar = injectBar();
/** Renders a slot of another component (the item's `#menu`). */
const Render = (p: { render: () => unknown }) => p.render();
Render.props = ["render"];
</script>

<template>
    <DropdownMenu v-if="bar && bar.overflow.value.length">
        <DropdownMenuTrigger as-child>
            <TooltipButton variant="ghost" size="icon-sm" class="size-7 shrink-0" side="bottom" :tooltip="t('shell.bar.more')" data-bar-more>
                <Ellipsis class="size-4" />
            </TooltipButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="min-w-48">
            <Render v-for="e in bar.overflow.value" :key="e.id" :render="e.menu" />
        </DropdownMenuContent>
    </DropdownMenu>
</template>
