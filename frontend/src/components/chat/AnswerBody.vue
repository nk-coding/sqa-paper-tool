<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { renderAnswer } from "@/lib/markdown";
import type { ChatSource, Verdict } from "@/lib/chatTypes";
import { sourceParts } from "./openSource";
import { useStreamReveal } from "./useStreamReveal";

/**
 * Markdown with `[n]` citation pills. A pill carries the check's verdict
 * (`data-verdict`, styled in index.css) and opens its source on click.
 * While streaming, text is revealed word-paced.
 */
const props = defineProps<{
    text: string;
    sources: ReadonlyMap<number, ChatSource>;
    verdicts?: ReadonlyMap<number, Verdict>;
    live?: boolean;
}>();
const emit = defineEmits<{ cite: [no: number] }>();
const { t } = useI18n();

const { shown } = useStreamReveal(() => props.text, () => !!props.live);

const html = computed(() => {
    const list = [...props.sources.values()];
    let out = renderAnswer(shown.value, list, {
        memo: !props.live,
        title: (no) => {
            const s = props.sources.get(no);
            if (!s) return undefined;
            const p = sourceParts(s);
            return [p.ref, p.label, p.page ? t("chat.page", { page: p.page }) : ""].filter(Boolean).join(" · ");
        },
    });
    // The verdict attribute goes on after sanitising: its values are our own.
    if (props.verdicts?.size) {
        out = out.replace(/data-citation="(\d+)"/g, (m, n: string) => {
            const v = props.verdicts?.get(Number(n));
            return v ? `${m} data-verdict="${v}"` : m;
        });
    }
    return out;
});

function onClick(e: MouseEvent) {
    const el = (e.target as HTMLElement | null)?.closest<HTMLElement>("[data-citation]");
    if (el?.dataset.citation) emit("cite", Number(el.dataset.citation));
}
</script>

<template>
    <!-- eslint-disable-next-line vue/no-v-html -- sanitised in lib/markdown -->
    <div class="agent-md text-sm leading-relaxed" @click="onClick" v-html="html" />
</template>
