<script setup lang="ts">
import { computed, inject, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { BookOpen, Star } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { EDITOR_CTX } from "@/components/editor/context";
import PdfViewer from "@/components/pdf/PdfViewer.vue";
import { versionedUrl } from "@/components/pdf/upload";
import { relatedApi } from "@/lib/relatedApi";
import type { Evidence, VerifyItem } from "@/lib/annotations/types";
import { usePdfStore } from "@/stores/pdf";

/**
 * The evidence of the current claim: one row per item (paper, key, text, who linked it; the
 * checker's decisive item starred) and the selected item's page with the passage highlighted.
 */
const props = defineProps<{ item: VerifyItem }>();
const emit = defineEmits<{ open: [ev: Evidence] }>();
const { t } = useI18n();
const ctx = inject(EDITOR_CTX)!;
const pdf = usePdfStore();
const evidence = computed<Evidence[]>(() => (props.item.type === "claim" ? props.item.evidence : []));
const decisive = computed(() => (props.item.type === "claim" ? props.item.check?.decisive?.address ?? null : null));
const addressOf = (e: Evidence) => e.address ?? `${e.paper_ref}#${e.item_key}`;
const selected = ref<string | null>(null);
const chosen = computed(() => evidence.value.find((e) => addressOf(e) === selected.value) ?? null);

const api = computed(() => relatedApi(ctx.projectId, { shareToken: ctx.shareToken, guestName: ctx.guestName.value }));
const url = computed(() => (chosen.value ? versionedUrl(api.value.pdfUrl(chosen.value.paper_id), chosen.value.file_id) : null));

function show(e: Evidence) {
    selected.value = addressOf(e);
    if (e.locator?.page) pdf.openAt(e.paper_id, e.locator.page, { rects: e.locator.rects, quote: e.text ?? undefined });
}

// A new claim: its decisive item (else the first) on screen right away.
watch(() => [props.item.id, evidence.value.length] as const, () => {
    const list = evidence.value;
    const pick = list.find((e) => addressOf(e) === decisive.value) ?? list[0];
    if (pick) show(pick);
    else selected.value = null;
}, { immediate: true });
</script>

<template>
    <section class="flex min-h-0 flex-1 flex-col" data-verify-evidence>
        <p class="shrink-0 px-3 pt-2 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">{{ t("annotations.verify.evidence") }}</p>
        <ul v-if="evidence.length" class="max-h-[40%] shrink-0 divide-y divide-border overflow-auto px-1">
            <li v-for="e in evidence" :key="addressOf(e)">
                <div
                    role="button"
                    tabindex="0"
                    class="flex w-full cursor-pointer items-start gap-2 rounded-md px-2 py-1.5 text-left hover:bg-accent/50"
                    :class="addressOf(e) === selected && 'bg-accent'"
                    :data-verify-evidence-row="addressOf(e)"
                    @click="show(e)"
                    @keydown.enter="show(e)"
                >
                    <Star v-if="addressOf(e) === decisive" class="mt-0.5 size-3.5 shrink-0 fill-current text-accent-amber" :aria-label="t('annotations.verification.decisive')" />
                    <span v-else class="size-3.5 shrink-0" />
                    <span class="min-w-0 flex-1">
                        <span class="block truncate text-xs font-medium">{{ e.title || e.paper_ref }}</span>
                        <span class="block font-mono text-[11px] text-muted-foreground">
                            {{ e.item_key }}<template v-if="e.locator?.page"> · p. {{ e.locator.page }}</template><template v-if="e.added_via && e.added_via !== 'user'"> · {{ t(`annotations.verification.via.${e.added_via}`) }}</template>
                        </span>
                        <span v-if="e.text" class="mt-0.5 line-clamp-3 block text-xs">{{ e.text }}</span>
                    </span>
                    <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('annotations.claims.openInReader')" @click.stop="emit('open', e)"><BookOpen /></TooltipButton>
                </div>
            </li>
        </ul>
        <p v-else class="px-3 py-2 text-xs text-muted-foreground">{{ t("annotations.verify.noEvidence") }}</p>
        <div class="mt-1 flex min-h-0 flex-1 flex-col" data-verify-pdf>
            <PdfViewer v-if="chosen && url" :key="chosen.paper_id" :kind="chosen.paper_id" :label="chosen.paper_ref" :url="url" :active="true" />
            <p v-else-if="chosen" class="p-4 text-xs text-muted-foreground">{{ t("annotations.verify.noPdf") }}</p>
        </div>
    </section>
</template>
