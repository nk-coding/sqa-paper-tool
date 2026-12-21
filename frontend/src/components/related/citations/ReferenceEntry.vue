<script setup lang="ts">
/** One reference in a marker's card (ReferenceCard): the entry and its actions. */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { BookOpen, ListOrdered, Plus } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import type { PaperReference } from "@/lib/paperCitations";

const props = defineProps<{ entry: PaperReference; canAdd: boolean; adding: boolean }>();
const emit = defineEmits<{ open: [paperId: string]; add: []; show: [] }>();
const { t } = useI18n();

const parsed = computed(() => props.entry.reference ?? {});
const authors = computed(() => {
    const a = parsed.value.authors ?? [];
    return a.length > 3 ? `${a.slice(0, 3).join(", ")} ${t("library.citations.etAl")}` : a.join(", ");
});
const meta = computed(() => [authors.value, parsed.value.venue, parsed.value.year].filter(Boolean).join(" · "));
/** Thin parsing (no title): the entry as printed. */
const raw = computed(() => (!parsed.value.title ? parsed.value.raw : null));
const identifiable = computed(() => !!(parsed.value.doi || parsed.value.arxiv || parsed.value.title));
</script>

<template>
    <div class="flex flex-col gap-1" :data-reference="entry.key">
        <p v-if="parsed.title" class="leading-snug font-medium">{{ parsed.title }}</p>
        <p v-if="meta" class="text-muted-foreground">{{ meta }}</p>
        <p v-if="raw" class="leading-snug">{{ raw }}</p>
        <p v-if="parsed.doi || parsed.arxiv" class="flex flex-wrap gap-x-2 font-mono text-[11px]">
            <a v-if="parsed.doi" :href="`https://doi.org/${parsed.doi}`" target="_blank" rel="noopener noreferrer" class="text-primary hover:underline">doi:{{ parsed.doi }}</a>
            <a v-if="parsed.arxiv" :href="`https://arxiv.org/abs/${parsed.arxiv}`" target="_blank" rel="noopener noreferrer" class="text-primary hover:underline">arXiv:{{ parsed.arxiv }}</a>
        </p>
        <div class="mt-0.5 flex flex-wrap items-center gap-1">
            <Button v-if="entry.match" size="xs" variant="outline" data-reference-open @click="emit('open', entry.match.paper_id)">
                <BookOpen />{{ t("library.citations.open") }}
            </Button>
            <Button v-else-if="canAdd && identifiable" size="xs" variant="outline" :disabled="adding" data-reference-add @click="emit('add')">
                <Plus />{{ adding ? t("library.citations.adding") : t("library.citations.add") }}
            </Button>
            <Button v-if="entry.locator?.page" size="xs" variant="ghost" data-reference-show @click="emit('show')">
                <ListOrdered />{{ t("library.citations.showInList") }}
            </Button>
        </div>
        <p v-if="entry.match" class="text-[11px] text-muted-foreground" data-reference-in-project>{{ t("library.citations.inProject") }}</p>
    </div>
</template>
