<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Copy, CornerDownLeft } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { authorShort } from "@/lib/paper";
import type { BibEntry } from "@/lib/annotations/types";
import type { Author } from "@/types";

/** One bibliography key: paper title/year (or the user .bib file and how it matched), copy/insert `\cite`. */
const props = defineProps<{ entry: BibEntry; canInsert: boolean }>();
const emit = defineEmits<{ copy: []; insert: [] }>();
const { t } = useI18n();

const authors = computed(() =>
    authorShort((props.entry.authors ?? []).map((a): Author => (typeof a === "string" ? { name: a } : a))),
);
const meta = computed(() => [authors.value, props.entry.year].filter(Boolean).join(", "));
</script>

<template>
    <li class="group flex items-start gap-2 px-3 py-1.5 text-xs">
        <div class="min-w-0 flex-1">
            <p class="flex items-center gap-1.5">
                <span class="truncate font-mono font-medium">{{ entry.key }}</span>
                <span v-if="entry.source === 'user'" class="shrink-0 rounded-md px-1.5 py-0.5 text-[11px]" :class="entry.match ? 'bg-house-in/15 text-house-in' : 'bg-accent-amber/15 text-accent-amber'">
                    {{ entry.match ? t(`annotations.refs.match.${entry.match}`) : t("annotations.refs.match.none") }}
                </span>
            </p>
            <p class="truncate text-muted-foreground">{{ entry.title || entry.paper_ref || "—" }}</p>
            <p v-if="meta || entry.bib_path" class="truncate text-[11px] text-muted-foreground">{{ [meta, entry.bib_path].filter(Boolean).join(" · ") }}</p>
        </div>
        <TooltipButton variant="ghost" size="icon-xs" class="opacity-0 group-hover:opacity-100 phone:opacity-100" :tooltip="t('annotations.refs.copyCite')" @click="emit('copy')"><Copy /></TooltipButton>
        <TooltipButton v-if="canInsert" variant="ghost" size="icon-xs" class="opacity-0 group-hover:opacity-100 phone:opacity-100" :tooltip="t('annotations.refs.insertCite')" @click="emit('insert')"><CornerDownLeft /></TooltipButton>
    </li>
</template>
