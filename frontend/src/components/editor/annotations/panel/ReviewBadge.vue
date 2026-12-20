<script setup lang="ts">
/**
 * The count on the rail's Review item (ADR 11 §1): open comments, pending suggestions and claims that
 * need work (`attentionCount`), in the panel's scope (the active file with *This file*, else the
 * document). Nothing while there is nothing; the number in a pill at the item's corner.
 */
import { computed } from "vue";
import { attentionCount, bindReviewScope, effectiveScope, reviewScope } from "@/lib/annotations/reviewPanel";
import { useSession } from "../../shell/inject";
import { useAnnotations } from "../useAnnotations";

const session = useSession();
const { store, ctx } = useAnnotations();
bindReviewScope(ctx.projectId);

const n = computed(() => {
    const file = effectiveScope(reviewScope.scope, session.shownLayout.value === "pdf") === "file" ? ctx.activeFileId.value : null;
    return attentionCount(store, (id) => (file ? id === file : !!id));
});
</script>

<template>
    <span
        v-if="n"
        class="pointer-events-none absolute top-0.5 right-0.5 min-w-4 rounded-full bg-primary px-1 text-center text-[10px] leading-4 font-medium text-primary-foreground tabular-nums ring-2 ring-desk"
        data-review-badge
    ><span data-review-count>{{ n > 99 ? "99+" : n }}</span></span>
</template>
