<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, ChevronDown, Library } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { paperTitle } from "@/lib/paper";
import type { ProjectPaper } from "@/types";

/**
 * The scope of a chat about to start, a pill under the start composer: all of the project's
 * analysed papers (the default, nothing picked) or a hand-picked set. The agent only reads
 * papers in scope.
 */
const props = defineProps<{ ready: ProjectPaper[] }>();
const picked = defineModel<string[]>({ required: true });
const { t } = useI18n();
const query = ref("");

const results = computed(() => {
    const q = query.value.trim().toLowerCase();
    return props.ready.filter((p) => !q || [p.title, p.ref, p.key].some((s) => s?.toLowerCase().includes(q)));
});
const label = computed(() =>
    picked.value.length ? t("chat.scope.ofPapers", picked.value.length) : t("chat.scope.all", { n: props.ready.length }),
);

function toggle(id: string) {
    picked.value = picked.value.includes(id) ? picked.value.filter((x) => x !== id) : [...picked.value, id];
}
</script>

<template>
    <Popover>
        <PopoverTrigger as-child>
            <Button variant="ghost" size="sm" class="h-7 text-xs text-muted-foreground" data-chat-scope>
                <Library class="size-3.5" />{{ label }}<ChevronDown class="size-3.5" />
            </Button>
        </PopoverTrigger>
        <PopoverContent align="start" class="w-96 space-y-2 p-2 text-xs">
            <p class="px-1 text-muted-foreground">{{ t("chat.scope.description") }}</p>
            <button
                type="button"
                class="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left hover:bg-accent"
                data-chat-scope-all
                @click="picked = []"
            >
                <Check class="size-3.5" :class="picked.length ? 'opacity-0' : 'opacity-100'" />
                {{ t("chat.scope.all", { n: ready.length }) }}
            </button>
            <template v-if="ready.length">
                <Input v-model="query" class="h-8 text-xs" :placeholder="t('chat.scope.search')" />
                <div class="max-h-60 divide-y divide-border overflow-y-auto rounded-md border">
                    <label v-for="p in results" :key="p.id" class="flex cursor-pointer items-center gap-2 px-2 py-1.5 hover:bg-accent">
                        <Checkbox :model-value="picked.includes(p.id)" @update:model-value="toggle(p.id)" />
                        <span class="shrink-0 font-mono text-muted-foreground">{{ p.key || p.ref }}</span>
                        <span class="truncate">{{ paperTitle(p) }}</span>
                    </label>
                </div>
            </template>
        </PopoverContent>
    </Popover>
</template>
