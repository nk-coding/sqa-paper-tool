<script setup lang="ts">
/**
 * The header of one group of the Review panel (ADR 11 §2): a file (its path and count; with the
 * review-all menu of that file for those who decide) or the pinned group (orphaned items, items the
 * PDF does not show). Sticky at the list's top while its rows scroll by; a click folds the group.
 */
import { ChevronRight } from "@lucide/vue";
import ReviewAllMenu from "@/components/editor/trackChanges/ReviewAllMenu.vue";

defineProps<{ label: string; count?: number; open: boolean; fileId?: string | null; reviewAll?: boolean; active?: boolean }>();
const emit = defineEmits<{ toggle: [] }>();
</script>

<template>
    <div class="sticky top-0 z-(--z-sticky) flex h-7 items-center gap-1 bg-panel-header pr-1 pl-1.5 text-[11px]" :data-review-group="fileId ?? undefined">
        <button
            type="button"
            class="flex min-w-0 flex-1 items-center gap-1 rounded-sm text-left outline-none focus-visible:ring-1 focus-visible:ring-ring"
            :class="active ? 'text-foreground' : 'text-muted-foreground hover:text-foreground'"
            :aria-expanded="open"
            @click="emit('toggle')"
        >
            <ChevronRight class="size-3.5 shrink-0 transition-transform" :class="open && 'rotate-90'" />
            <span class="min-w-0 truncate" :class="fileId && 'font-mono'">{{ label }}</span>
            <span v-if="count !== undefined" class="shrink-0 tabular-nums">{{ count }}</span>
        </button>
        <ReviewAllMenu v-if="reviewAll && fileId" :file-id="fileId" />
    </div>
</template>
