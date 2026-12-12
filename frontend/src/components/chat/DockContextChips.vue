<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { BookOpen, FileCode2, Pin, X } from "@lucide/vue";
import { TooltipHint } from "@/components/ui/tooltip";
import { useRelatedStore } from "@/components/related/store";
import { fileLabel, type ChipKind, type ContextChip } from "./context";

/**
 * The context chips above the dock's composer: the editor's file + selection, the open paper
 * (+ item), a pinned selection from "ask about this". A click toggles a chip; the pinned one is
 * removed with its ×. What is on goes with the next message.
 */
const props = defineProps<{ chips: ContextChip[] }>();
const emit = defineEmits<{ toggle: [kind: ChipKind]; unpin: [] }>();
const { t } = useI18n();
const related = useRelatedStore();

const ICONS = { file: FileCode2, paper: BookOpen, pinned: Pin } as const;

function label(c: ContextChip): string {
    if (c.context.file) return fileLabel(c.context);
    const p = c.context.paper_id ? related.byId(c.context.paper_id) : null;
    const name = p?.ref ?? t("chat.dock.context.paper");
    return c.context.item_key ? `${name} #${c.context.item_key}` : name;
}
const rows = computed(() => props.chips.map((c) => ({ ...c, label: label(c), hint: t(`chat.dock.context.${c.kind}Hint`) })));
</script>

<template>
    <ul v-if="rows.length" class="flex flex-wrap gap-1" :aria-label="t('chat.dock.context.title')">
        <li v-for="c in rows" :key="c.kind" class="flex">
            <TooltipHint :text="c.hint" side="top">
                <button
                    type="button"
                    class="flex max-w-52 items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] transition-colors"
                    :class="c.on ? 'border-primary/40 bg-primary/10 text-foreground' : 'border-border text-muted-foreground line-through'"
                    :aria-pressed="c.on"
                    :data-dock-chip="c.kind"
                    @click="c.kind === 'pinned' ? undefined : emit('toggle', c.kind)"
                >
                    <component :is="ICONS[c.kind]" class="size-3 shrink-0" />
                    <span class="truncate font-mono">{{ c.label }}</span>
                    <X
                        v-if="c.kind === 'pinned'"
                        class="size-3 shrink-0 hover:text-destructive"
                        role="button"
                        :aria-label="t('chat.dock.context.unpin')"
                        @click.stop="emit('unpin')"
                    />
                </button>
            </TooltipHint>
        </li>
    </ul>
</template>
