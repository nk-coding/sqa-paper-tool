<script setup lang="ts">
/** An icon button of a fitting bar: a `TooltipButton` in the bar, a menu item in its "…" menu. */
import type { Component } from "vue";
import { TooltipButton } from "@/components/ui/button";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu";
import BarItem from "./BarItem.vue";

defineOptions({ inheritAttrs: false });
withDefaults(
    defineProps<{ icon: Component; label: string; tooltip?: string; priority?: number; disabled?: boolean; side?: "top" | "bottom"; align?: "start" | "center" | "end" }>(),
    { tooltip: undefined, priority: 50, side: "bottom", align: "center" },
);
const emit = defineEmits<{ click: [] }>();
</script>

<template>
    <BarItem :priority="priority">
        <TooltipButton v-bind="$attrs" variant="ghost" size="icon-sm" :side="side" :align="align" :disabled="disabled" :tooltip="tooltip ?? label" @click="emit('click')">
            <component :is="icon" class="size-4" />
        </TooltipButton>
        <template #menu>
            <DropdownMenuItem :disabled="disabled" @select="emit('click')"><component :is="icon" />{{ label }}</DropdownMenuItem>
        </template>
    </BarItem>
</template>
