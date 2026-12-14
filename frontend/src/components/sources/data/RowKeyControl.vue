<script setup lang="ts">
/**
 * A CSV/TSV source's row key (`PUT …/settings {row_key}`): the columns that identify a row across
 * versions, so citations follow rows by key instead of by content. Editors choose the columns; the
 * server refuses columns that do not identify every row of the newest version. Others see the key.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { KeyRound } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { TooltipHint } from "@/components/ui/tooltip";
import { errorText } from "@/lib/api";
import type { SourcesApi } from "@/lib/sources/api";
import type { SourceBrief } from "@/lib/sources/types";

const props = defineProps<{ api: SourcesApi; source: SourceBrief; header: string[]; editable: boolean }>();
const emit = defineEmits<{ saved: [source: SourceBrief] }>();
const { t } = useI18n();
const open = ref(false);
const chosen = ref<string[]>([]);
const busy = ref(false);
const error = ref<string | null>(null);
const current = computed(() => props.source.settings?.row_key ?? []);
const label = computed(() => (current.value.length ? t("sources.data.rowKey.set", { cols: current.value.join(", ") }) : t("sources.data.rowKey.none")));
const names = computed(() => [...new Set(props.header.filter((h) => h.trim()))]);

watch(open, (o) => {
    if (!o) return;
    chosen.value = [...current.value];
    error.value = null;
});

function toggle(name: string, on: boolean) {
    chosen.value = on ? [...chosen.value, name].slice(0, 8) : chosen.value.filter((c) => c !== name);
}

async function save(key: string[] | null) {
    busy.value = true;
    error.value = null;
    try {
        emit("saved", await props.api.setRowKey(props.source.key, key && key.length ? key : null));
        open.value = false;
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <Popover v-if="editable" v-model:open="open">
        <TooltipHint :text="t('sources.data.rowKey.hint')">
            <PopoverTrigger as-child>
                <Button size="xs" variant="ghost" class="max-w-56 text-[11px]" data-row-key><KeyRound /><span class="truncate">{{ label }}</span></Button>
            </PopoverTrigger>
        </TooltipHint>
        <PopoverContent align="end" class="w-72 p-0 text-xs" data-row-key-popover>
            <div class="space-y-1 border-b border-border bg-panel-header p-2">
                <p class="font-medium">{{ t("sources.data.rowKey.title") }}</p>
                <p class="text-[11px] text-muted-foreground">{{ t("sources.data.rowKey.intro") }}</p>
            </div>
            <ul class="max-h-60 divide-y divide-border overflow-auto">
                <li v-for="name in names" :key="name">
                    <label class="flex cursor-pointer items-center gap-2 px-2 py-1 hover:bg-accent/50" :data-row-key-col="name">
                        <Checkbox :model-value="chosen.includes(name)" @update:model-value="(v) => toggle(name, !!v)" />
                        <span class="truncate font-mono">{{ name }}</span>
                    </label>
                </li>
            </ul>
            <p v-if="error" class="px-2 py-1.5 text-destructive" data-row-key-error>{{ error }}</p>
            <div class="flex justify-end gap-1.5 border-t border-border p-2">
                <Button v-if="current.length" size="xs" variant="ghost" :disabled="busy" data-row-key-clear @click="save(null)">{{ t("sources.data.rowKey.clear") }}</Button>
                <Button size="xs" :disabled="busy || !chosen.length" data-row-key-save @click="save(chosen)">{{ t("sources.data.rowKey.save") }}</Button>
            </div>
        </PopoverContent>
    </Popover>
    <TooltipHint v-else-if="current.length" :text="t('sources.data.rowKey.hint')">
        <span class="inline-flex max-w-56 items-center gap-1 truncate rounded-full bg-muted px-1.5 py-px text-[11px] text-muted-foreground" data-row-key-pill>
            <KeyRound class="size-3 shrink-0" aria-hidden="true" />{{ label }}
        </span>
    </TooltipHint>
</template>
