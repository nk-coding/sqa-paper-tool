<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import { ExternalLink } from "@lucide/vue";
import type { ChatSource, Verdict } from "@/lib/chatTypes";
import { useRowListKeys } from "@/lib/rowList";
import { useRelated } from "@/components/related/context";
import { sourceParts } from "./openSource";

/**
 * "Sources of this answer": every cited place, grouped per paper; a row
 * opens the reader at the item. The verdict of the check tints the number.
 */
const props = defineProps<{
    sources: ChatSource[];
    verdicts?: ReadonlyMap<number, Verdict>;
    activeNo?: number | null;
}>();
const emit = defineEmits<{ open: [src: ChatSource] }>();
const { t } = useI18n();
const { to } = useRelated();
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

const groups = computed(() => {
    const by = new Map<string, { ref: string; title: string | null; paperId: string | null; items: ChatSource[] }>();
    for (const s of props.sources) {
        const k = s.paper_id ?? s.ref ?? "?";
        if (!by.has(k)) by.set(k, { ref: s.ref ?? k, title: s.title, paperId: s.paper_id, items: [] });
        by.get(k)!.items.push(s);
    }
    return [...by.values()];
});
const VERDICT = { supported: "text-house-in", partial: "text-accent-amber", unsupported: "text-destructive" } as const;
</script>

<template>
    <div ref="list" class="min-h-0 flex-1 overflow-y-auto">
        <p v-if="!sources.length" class="p-4 text-xs text-muted-foreground">{{ t("chat.sources.empty") }}</p>
        <section v-for="g in groups" :key="g.ref" class="border-b border-border">
            <header class="flex items-start gap-1.5 bg-panel-header px-3 py-1.5">
                <div class="min-w-0 flex-1">
                    <p class="truncate text-xs font-medium">{{ g.title || g.ref }}</p>
                    <p class="truncate font-mono text-[11px] text-muted-foreground">{{ g.ref }}</p>
                </div>
                <RouterLink
                    v-if="g.paperId"
                    :to="to('paper', { paperId: g.paperId })"
                    class="mt-0.5 text-muted-foreground hover:text-foreground"
                    :aria-label="t('chat.sources.openPaper')"
                >
                    <ExternalLink class="size-3.5" />
                </RouterLink>
            </header>
            <ul class="divide-y divide-border">
                <li v-for="s in g.items" :key="s.no">
                    <button
                        type="button"
                        class="row-focus flex w-full gap-2 px-3 py-1.5 text-left text-xs hover:bg-accent"
                        :class="activeNo === s.no && 'bg-accent'"
                        :aria-current="activeNo === s.no ? 'true' : undefined"
                        :data-source="s.no"
                        data-row
                        @click="emit('open', s)"
                    >
                        <span class="shrink-0 font-medium tabular-nums" :class="verdicts?.get(s.no) ? VERDICT[verdicts.get(s.no)!] : 'text-primary'">[{{ s.no }}]</span>
                        <span class="min-w-0 flex-1">
                            <span class="block truncate text-muted-foreground">
                                {{ sourceParts(s).label }}<template v-if="sourceParts(s).page"> · {{ t("chat.page", { page: sourceParts(s).page }) }}</template>
                            </span>
                            <span v-if="s.quote" class="line-clamp-3 leading-snug">{{ s.quote }}</span>
                        </span>
                    </button>
                </li>
            </ul>
        </section>
    </div>
</template>
