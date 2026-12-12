<script setup lang="ts">
import { MessageSquare, PenLine, ShieldCheck } from "@lucide/vue";
import type { MarginKind } from "@/lib/annotations/marginEntries";

/** The icon of an annotation kind, in the colour of its gutter dot (comment amber, claim blue, suggestion green). */
defineProps<{ kind: MarginKind }>();
const ICONS = { thread: MessageSquare, claim: ShieldCheck, suggestion: PenLine };
const TONES = { thread: "text-accent-amber", claim: "text-accent-blue", suggestion: "text-house-in" };
</script>

<template>
    <component :is="ICONS[kind]" class="size-3.5 shrink-0" :class="TONES[kind]" aria-hidden="true" />
</template>
