<script setup lang="ts">
/**
 * A paper read as text on a phone (ADR 7 §3): headings, paragraphs, figures and tables (tap to enlarge),
 * display equations, reflowed to the screen. Sentences and items the project cites as evidence are
 * marked, with a small E1, E2 … pill that opens the citing claim; `focus` (an item key, from `?item=` or
 * the outline) is scrolled to and stays marked. Citation markers are pills with the reference card (ADR 12 §4).
 */
import { nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import type { TextBlock } from "@/types";
import CitedText from "@/components/related/citations/CitedText.vue";
import ReferenceCardHost from "@/components/related/citations/ReferenceCardHost.vue";
import type { EvidenceMark, FloatBlock } from "./readerText";

const props = defineProps<{
    paperId: string;
    blocks: TextBlock[];
    marks: ReadonlyMap<string, EvidenceMark>;
    imageUrl: (key: string) => string;
    focus: string | null;
}>();
const emit = defineEmits<{ figure: [block: FloatBlock]; evidence: [mark: EvidenceMark] }>();
const { t } = useI18n();
const root = ref<HTMLElement | null>(null);

const HEADING = ["text-lg font-semibold", "text-base font-semibold", "text-[15px] font-medium"];
const heading = (level: number) => HEADING[Math.min(level, HEADING.length) - 1];

watch(() => [props.focus, props.blocks] as const, async ([key]) => {
    if (!key) return;
    await nextTick();
    root.value?.querySelector(`[data-text-key="${CSS.escape(key)}"]`)?.scrollIntoView({ block: "center" });
}, { immediate: true });
</script>

<template>
    <ReferenceCardHost>
    <article ref="root" class="space-y-3 px-4 py-4 text-[15px] leading-relaxed" data-paper-text>
        <template v-for="(b, i) in blocks" :key="b.key ?? `b${i}`">
            <h2 v-if="b.kind === 'section'" class="pt-2" :class="heading(b.level)" :data-text-key="b.key">{{ b.label || b.text }}</h2>
            <p v-else-if="b.kind === 'paragraph'">
                <template v-for="s in b.sentences" :key="s.key">
                    <span
                        :data-text-key="s.key"
                        :class="[marks.has(s.key) && 'rounded-sm bg-accent-blue/15', focus === s.key && 'rounded-sm ring-2 ring-accent-blue/50']"
                        :data-evidence="marks.has(s.key) || undefined"
                    ><CitedText :text="s.text" :citations="s.citations" :paper-id="paperId" :sentence="s.key" /></span>
                    <button
                        v-if="marks.get(s.key)"
                        type="button"
                        class="mx-0.5 rounded-full bg-accent-blue/15 px-1.5 align-baseline text-[11px] font-medium text-accent-blue tabular-nums"
                        :aria-label="t('mobile.reader.evidence', { n: marks.get(s.key)!.no })"
                        data-inline-target
                        data-evidence-pill
                        @click="emit('evidence', marks.get(s.key)!)"
                    >E{{ marks.get(s.key)!.no }}</button>{{ " " }}
                </template>
            </p>
            <figure v-else-if="b.kind === 'figure' || b.kind === 'table'" class="my-2" :data-text-key="b.key">
                <button
                    type="button"
                    class="block w-full overflow-hidden rounded-md bg-white p-1"
                    :class="(marks.has(b.key) || focus === b.key) && 'ring-2 ring-accent-blue/50'"
                    :aria-label="t('mobile.reader.enlarge', { label: b.label || b.key })"
                    data-figure
                    @click="emit('figure', b)"
                >
                    <img :src="imageUrl(b.key)" :alt="b.caption || b.label || b.key" loading="lazy" class="mx-auto max-h-80 w-auto max-w-full object-contain" />
                </button>
                <figcaption class="mt-1 text-[13px] leading-snug text-muted-foreground">
                    <span class="font-mono text-[11px]">{{ b.key }} · {{ t("mobile.reader.tapToEnlarge") }}</span>
                    <span class="block">{{ b.caption || b.label }}</span>
                </figcaption>
            </figure>
            <div v-else-if="b.kind === 'equation'" class="overflow-x-auto rounded-md bg-muted/50 px-3 py-2 font-mono text-[13px]" :data-text-key="b.key">{{ b.text }}</div>
        </template>
    </article>
    </ReferenceCardHost>
</template>
