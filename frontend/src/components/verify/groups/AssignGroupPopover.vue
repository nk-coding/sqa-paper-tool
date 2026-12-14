<script setup lang="ts">
import { nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Check, Layers, Plus } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { ValidationGroup } from "@/lib/annotations/types";
import { focusRow, rowsOf, useRowListKeys } from "@/lib/rowList";

/**
 * Move claims to a validation group (Verify key G, the margin card's "Move to group"): the groups
 * as rows (↑/↓, Enter; the current one checked), "Ungrouped", and a field that creates a group and
 * moves the claims into it. A popover rather than a menu, so the field takes its keys.
 */
const props = defineProps<{ groups: readonly ValidationGroup[]; current: string | null; count?: number; busy?: boolean }>();
const emit = defineEmits<{ assign: [groupId: string | null]; create: [name: string] }>();
const open = defineModel<boolean>("open", { default: false });
const { t } = useI18n();
const list = ref<HTMLElement | null>(null);
const name = ref("");
useRowListKeys(list);

watch(open, async (o) => {
    if (!o) return;
    name.value = "";
    await nextTick();
    const rows = list.value ? rowsOf(list.value) : [];
    const here = rows.find((r) => r.dataset.groupChoice === (props.current ?? "")) ?? rows[0];
    if (here) focusRow(here);
});

function pick(groupId: string | null) {
    open.value = false;
    emit("assign", groupId);
}

function create() {
    if (!name.value.trim()) return;
    open.value = false;
    emit("create", name.value.trim());
}
</script>

<template>
    <Popover v-model:open="open">
        <PopoverTrigger as-child>
            <slot />
        </PopoverTrigger>
        <PopoverContent align="start" class="w-64 p-0 text-xs" data-assign-group>
            <p class="border-b border-border bg-panel-header px-3 py-1.5 font-medium">
                {{ count && count > 1 ? t("annotations.groups.assignSelected", { n: count }) : t("annotations.groups.assign") }}
            </p>
            <ul ref="list" class="max-h-64 divide-y divide-border overflow-auto" role="listbox" :aria-label="t('annotations.groups.title')">
                <li v-for="g in [...groups, null]" :key="g?.id ?? 'none'">
                    <button
                        type="button"
                        role="option"
                        class="row-focus flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-accent/50"
                        :aria-selected="(g?.id ?? null) === current"
                        :data-group-choice="g?.id ?? ''"
                        data-row
                        :disabled="busy"
                        @click="pick(g?.id ?? null)"
                    >
                        <Layers class="size-3.5 shrink-0" :class="g ? 'text-accent-blue' : 'text-muted-foreground'" aria-hidden="true" />
                        <span class="min-w-0 flex-1 truncate" :class="!g && 'text-muted-foreground'">{{ g?.name ?? t("annotations.groups.ungrouped") }}</span>
                        <Check class="size-3.5 shrink-0" :class="(g?.id ?? null) === current ? 'opacity-100' : 'opacity-0'" aria-hidden="true" />
                    </button>
                </li>
            </ul>
            <form class="flex items-center gap-1.5 border-t border-border p-2" @submit.prevent="create">
                <Input v-model="name" class="h-7 text-xs md:text-xs" maxlength="200" :placeholder="t('annotations.groups.newName')" :aria-label="t('annotations.groups.newName')" data-new-group-name />
                <TooltipButton type="submit" size="icon-xs" variant="outline" class="size-7" :disabled="busy || !name.trim()" :tooltip="t('annotations.groups.newAndAssign')"><Plus /></TooltipButton>
            </form>
        </PopoverContent>
    </Popover>
</template>
