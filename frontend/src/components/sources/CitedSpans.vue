<script setup lang="ts">
/**
 * Where claims cite this source: one chip per cited span (its selector, *changed* or *lost*), the count
 * of claims; a chip selects that span at the version the evidence is on.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import type { SourceCitation } from "@/lib/sources/types";

const props = defineProps<{ evidence: SourceCitation[]; selector: string }>();
const emit = defineEmits<{ pick: [c: SourceCitation] }>();
const { t } = useI18n();

const spans = computed(() => {
    const out = new Map<string, SourceCitation & { claims: number }>();
    for (const e of props.evidence) {
        const key = `${e.selector}@${e.version}:${e.state}`;
        const hit = out.get(key);
        if (hit) hit.claims++;
        else out.set(key, { ...e, claims: 1 });
    }
    return [...out.values()];
});
const claims = computed(() => new Set(props.evidence.map((e) => e.claim_id)).size);
const tone = (c: SourceCitation) =>
    c.state === "lost" ? "bg-destructive/10 text-destructive" : c.prev_version ? "bg-accent-amber/15 text-accent-amber" : "bg-muted text-muted-foreground";
</script>

<template>
    <div v-if="evidence.length" class="flex min-w-0 items-center gap-1.5 overflow-x-auto text-[11px] scrollbar-none" data-source-cited>
        <span class="shrink-0 text-muted-foreground">{{ t("sources.view.cited", { n: claims }, claims) }}</span>
        <button
            v-for="c in spans"
            :key="`${c.selector}@${c.version}:${c.state}`"
            type="button"
            class="shrink-0 rounded-full px-1.5 py-px font-mono outline-none hover:ring-1 hover:ring-border focus-visible:ring-3 focus-visible:ring-ring/50"
            :class="[tone(c), c.selector === selector && 'ring-1 ring-accent-blue']"
            :data-cited-span="c.selector"
            @click="emit('pick', c)"
        >
            {{ c.selector || t("sources.evidence.whole") }}<template v-if="c.claims > 1"> ×{{ c.claims }}</template><template v-if="c.state === 'lost'"> · {{ t("sources.evidence.lost") }}</template><template v-else-if="c.prev_version"> · {{ t("sources.evidence.changed") }}</template>
        </button>
    </div>
</template>
