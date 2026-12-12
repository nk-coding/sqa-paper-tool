<script setup lang="ts">
/**
 * One item of a rail (AppRail, ProjectRail): a 40 px square (RAIL_BUTTON) with a 20 px icon in its
 * centre, its name as a tooltip (never as text), the active state marked by the background only. A link when `to` is given — a `select`
 * handler that calls `preventDefault()` keeps the route (the project rail toggles its side
 * panel that way) — otherwise a button.
 */
import type { Component } from "vue";
import { RouterLink, type RouteLocationRaw } from "vue-router";
import { TooltipHint } from "@/components/ui/tooltip";
import { RAIL_BUTTON } from "./nav";

defineOptions({ inheritAttrs: false });
const props = defineProps<{ icon: Component; label: string; to?: RouteLocationRaw; active?: boolean }>();
const emit = defineEmits<{ select: [e: MouseEvent] }>();

function onClick(e: MouseEvent, navigate?: (e: MouseEvent) => unknown) {
    emit("select", e);
    if (!e.defaultPrevented && navigate) void navigate(e);
    else if (props.to) e.preventDefault();
}

const base = "relative flex items-center justify-center rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50";
</script>

<template>
    <TooltipHint :text="label" side="right">
        <RouterLink v-if="to" v-slot="{ href, navigate }" :to="to" custom>
            <a
                v-bind="$attrs"
                :href="href"
                :aria-label="label"
                :aria-current="active ? 'page' : undefined"
                :class="[base, RAIL_BUTTON, active ? 'bg-sidebar-accent text-foreground' : 'text-muted-foreground hover:bg-sidebar-accent/60 hover:text-foreground']"
                @click="onClick($event, navigate)"
            >
                <component :is="icon" class="size-5" :stroke-width="active ? 2 : 1.75" />
                <slot />
            </a>
        </RouterLink>
        <button
            v-else
            v-bind="$attrs"
            type="button"
            :aria-label="label"
            :aria-pressed="active ? 'true' : undefined"
            :class="[base, RAIL_BUTTON, active ? 'bg-sidebar-accent text-foreground' : 'text-muted-foreground hover:bg-sidebar-accent/60 hover:text-foreground']"
            @click="onClick($event)"
        >
            <component :is="icon" class="size-5" :stroke-width="active ? 2 : 1.75" />
            <slot />
        </button>
    </TooltipHint>
</template>
