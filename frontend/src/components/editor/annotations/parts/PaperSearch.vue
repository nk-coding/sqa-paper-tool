<script setup lang="ts">
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";
import { useAnnotationsStore } from "@/lib/annotations/store";
import { paperTitle } from "@/lib/paper";
import type { Paper } from "@/types";

/** Search the project's related-work papers (title, ref, authors) and pick one. */
defineProps<{ placeholder?: string }>();
const emit = defineEmits<{ pick: [paper: Paper] }>();
const { t } = useI18n();
const store = useAnnotationsStore();

const query = ref("");
const results = ref<Paper[]>([]);
const error = ref<string | null>(null);
let timer: ReturnType<typeof setTimeout> | undefined;

watch(query, (q) => {
    clearTimeout(timer);
    if (!q.trim()) {
        results.value = [];
        return;
    }
    timer = setTimeout(async () => {
        try {
            results.value = await store.api().papers.list(q.trim());
            error.value = null;
        } catch (err) {
            error.value = errorText(err);
        }
    }, 200);
});
</script>

<template>
    <div class="space-y-1">
        <Input v-model="query" class="h-7 text-xs md:text-xs" :placeholder="placeholder ?? t('annotations.search.paper')" />
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        <ul v-if="results.length" class="divide-y divide-border rounded-md border">
            <li v-for="p in results" :key="p.id">
                <button type="button" class="flex w-full min-w-0 items-baseline gap-2 px-2 py-1 text-left text-xs hover:bg-accent" @click="emit('pick', p)">
                    <span class="truncate">{{ paperTitle(p) }}</span>
                    <span class="ml-auto shrink-0 font-mono text-[11px] text-muted-foreground">{{ p.ref }}{{ p.year ? ` · ${p.year}` : "" }}</span>
                </button>
            </li>
        </ul>
    </div>
</template>
