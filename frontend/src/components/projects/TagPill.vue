<script setup lang="ts">
/** A personal project tag as a pill: its colour a dot before the name (lib/projectTags.ts). */
import { TAG_DOT, type ProjectTag } from "@/lib/projectTags";

defineProps<{ tag: ProjectTag }>();
</script>

<template>
    <span class="inline-flex max-w-40 min-w-0 items-center gap-1 rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground" data-tag-pill>
        <span class="size-1.5 shrink-0 rounded-full" :class="TAG_DOT[tag.colour]" aria-hidden="true" />
        <span class="truncate">{{ tag.name }}</span>
    </span>
</template>
