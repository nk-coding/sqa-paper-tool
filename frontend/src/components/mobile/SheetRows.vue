<script setup lang="ts">
/**
 * Rows of places and actions in a sheet (More, the account sheet): icon, label, a chevron on links.
 * A row is a link (`to`) or an action (`run`); either closes the sheet (`chosen`). Each row carries
 * `data-<name>="<id>"`.
 */
import type { Component } from "vue";
import { RouterLink, type RouteLocationRaw } from "vue-router";
import { ChevronRight } from "@lucide/vue";

export interface SheetRow {
    id: string;
    icon: Component;
    label: string;
    to?: RouteLocationRaw;
    run?: () => void;
}

defineProps<{ rows: SheetRow[]; name: string }>();
const emit = defineEmits<{ chosen: [] }>();
const ROW = "flex min-h-12 w-full items-center gap-3 px-4 text-left text-[15px] outline-none focus-visible:bg-accent";

function run(r: SheetRow) {
    emit("chosen");
    r.run?.();
}
</script>

<template>
    <ul class="divide-y divide-border/60 pb-2">
        <li v-for="r in rows" :key="r.id">
            <RouterLink v-if="r.to" v-slot="{ href, navigate }" :to="r.to" custom>
                <a :href="href" :class="ROW" v-bind="{ [`data-${name}`]: r.id }" @click="(e) => { emit('chosen'); navigate(e); }">
                    <component :is="r.icon" class="size-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                    <span class="min-w-0 flex-1 truncate">{{ r.label }}</span>
                    <ChevronRight class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                </a>
            </RouterLink>
            <button v-else type="button" :class="ROW" v-bind="{ [`data-${name}`]: r.id }" @click="run(r)">
                <component :is="r.icon" class="size-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                <span class="min-w-0 flex-1 truncate">{{ r.label }}</span>
            </button>
        </li>
    </ul>
</template>
