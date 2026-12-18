<script setup lang="ts">
/**
 * A comment's text with its @-mentions as pills showing the member's display name (ADR 6 §2). Only the
 * mentions the server resolved (project members) become pills; any other `@word` stays text.
 */
import { computed } from "vue";
import { bodyParts, type MentionPerson } from "@/lib/notifications/mentions";

const props = defineProps<{ body: string; mentions?: MentionPerson[] }>();
const parts = computed(() => bodyParts(props.body, props.mentions ?? []));
</script>

<template>
    <p class="whitespace-pre-wrap">
        <template v-for="(part, i) in parts" :key="i">
            <span
                v-if="'person' in part"
                class="rounded-full bg-accent-blue/15 px-1.5 font-medium text-foreground"
                :data-mention="part.person.username"
            >@{{ part.person.display_name }}</span>
            <template v-else>{{ part.text }}</template>
        </template>
    </p>
</template>
