<script setup lang="ts">
/**
 * The project list header's tag controls: one chip per personal tag (selecting tags shows the
 * projects carrying every selected one), "group by tag" and the manage-tags dialog. The chips scroll
 * sideways when there are many (no bar, like a tab strip).
 */
import { useI18n } from "vue-i18n";
import { Layers, Tags, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { TAG_DOT, type ProjectTag } from "@/lib/projectTags";

defineProps<{ tags: ProjectTag[] }>();
const selected = defineModel<string[]>("selected", { required: true });
const grouped = defineModel<boolean>("grouped", { required: true });
const emit = defineEmits<{ manage: [] }>();
const { t } = useI18n();

function toggle(id: string) {
    selected.value = selected.value.includes(id) ? selected.value.filter((x) => x !== id) : [...selected.value, id];
}
const chip = (on: boolean) => [
    "inline-flex h-6 shrink-0 items-center gap-1 rounded-full px-2 text-[11px] outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
    on ? "bg-background font-medium text-foreground shadow-xs" : "text-muted-foreground hover:bg-accent hover:text-foreground",
];
</script>

<template>
    <div class="flex min-w-0 flex-1 items-center gap-1" role="toolbar" :aria-label="t('editor.projects.tags.filter')" data-testid="tag-filter-bar">
        <div v-if="tags.length" class="flex min-w-0 items-center gap-0.5 overflow-x-auto scrollbar-none">
            <button
                v-for="tag in tags"
                :key="tag.id"
                type="button"
                :class="chip(selected.includes(tag.id))"
                :aria-pressed="selected.includes(tag.id)"
                :data-tag-chip="tag.name"
                @click="toggle(tag.id)"
            >
                <span class="size-1.5 shrink-0 rounded-full" :class="TAG_DOT[tag.colour]" aria-hidden="true" />
                <span class="max-w-32 truncate">{{ tag.name }}</span>
            </button>
        </div>
        <TooltipButton v-if="selected.length" variant="ghost" size="icon-xs" :tooltip="t('editor.projects.tags.clear')" @click="selected = []">
            <X />
        </TooltipButton>
        <TooltipButton
            v-if="tags.length"
            variant="ghost"
            size="icon-xs"
            :class="grouped ? 'bg-accent text-foreground' : 'text-muted-foreground'"
            :aria-pressed="grouped"
            :tooltip="t('editor.projects.tags.groupBy')"
            data-testid="group-by-tag"
            @click="grouped = !grouped"
        >
            <Layers />
        </TooltipButton>
        <TooltipButton variant="ghost" size="icon-xs" class="text-muted-foreground" :tooltip="t('editor.projects.tags.manage')" data-testid="manage-tags" @click="emit('manage')">
            <Tags />
        </TooltipButton>
    </div>
</template>
