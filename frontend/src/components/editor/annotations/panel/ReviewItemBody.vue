<script setup lang="ts">
/**
 * One review item opened: the comment thread (replies, reply box), the claim (evidence, checker,
 * review) or the suggestion (accept / reject), expanded or folded. The Review panel's focused row
 * (ADR 11 §2), its aligned cards (§2a, folded until focused) and the phone's item sheet (ADR 7 §3) all
 * show this, so a feature lands in every shell. `on` are
 * the card's handlers (margin/handlers.ts, claimActions.ts), which each shell may adapt.
 */
import { computed } from "vue";
import type { MarginEntry } from "@/lib/annotations/marginEntries";
import { useAuthStore } from "@/stores/auth";
import type { useClaimActions } from "../claimActions";
import { groupOf } from "../margin/handlers";
import SuggestionCard from "../margin/SuggestionCard.vue";
import ThreadCard from "../margin/ThreadCard.vue";
import ClaimRow from "../parts/ClaimRow.vue";
import type { useAnnotations } from "../useAnnotations";

const props = withDefaults(
    defineProps<{
        entry: MarginEntry;
        a: ReturnType<typeof useAnnotations>;
        claimActions: ReturnType<typeof useClaimActions>;
        on: Record<string, (...args: never[]) => unknown>;
        path?: string;
        /** Put the cursor into the reply box when it opens (not on a phone: the keyboard would cover it). */
        focusReply?: boolean;
        expanded?: boolean;
    }>(),
    { path: undefined, focusReply: true, expanded: true },
);
const auth = useAuthStore();
const meId = computed(() => (props.a.ctx.shareToken ? null : (auth.me?.id ?? null)));
</script>

<template>
    <ThreadCard
        v-if="entry.kind === 'thread'"
        :thread="entry.item"
        :expanded="expanded"
        :can-comment="a.rights.value.comment"
        :me-id="meId"
        :busy="a.busy.value === entry.key"
        :focus-reply="focusReply"
        v-on="on"
    />
    <ClaimRow
        v-else-if="entry.kind === 'claim'"
        card
        :expanded="expanded"
        :active="expanded"
        :claim="entry.item"
        :path="path"
        :can-edit="a.rights.value.claim"
        :can-pick="!a.ctx.shareToken"
        :busy="a.busy.value === entry.key"
        :candidates="claimActions.candidates.get(entry.key) ?? null"
        :manual-check="claimActions.checks.get(entry.key) ?? null"
        v-on="on"
    />
    <SuggestionCard
        v-else
        :suggestion="entry.item"
        :expanded="expanded"
        :can-decide="a.rights.value.decide"
        :busy="a.busy.value === entry.key"
        :group="expanded ? groupOf(a.store.pending, entry.item).length : 1"
        v-on="on"
    />
</template>
