<script setup lang="ts">
import { computed, inject, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { BookOpen, Paperclip, Star, Trash2 } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { EDITOR_CTX } from "@/components/editor/context";
import CiteLabel from "@/components/common/CiteLabel.vue";
import CitedText from "@/components/related/citations/CitedText.vue";
import PaperPdf from "@/components/related/citations/PaperPdf.vue";
import ReferenceCardHost from "@/components/related/citations/ReferenceCardHost.vue";
import { versionedUrl } from "@/components/pdf/upload";
import { relatedApi } from "@/lib/relatedApi";
import { isSourceEvidence, type Evidence, type VerifyItem } from "@/lib/annotations/types";
import SourceEvidenceView from "@/components/sources/SourceEvidenceView.vue";
import { kindIcon } from "@/components/sources/kinds";
import { evidenceAddressOf, evidenceSpan, evidenceTitle, sourceEvidenceChanged } from "@/lib/sources/evidence";
import { usePdfStore } from "@/stores/pdf";

/**
 * The evidence of the current claim: one row per item (paper and key, or source and span; text, who
 * linked it; the checker's decisive item starred) and below the selected item: a paper's page with the
 * passage highlighted, a source in its kind's viewer focused on the span (changed spans as a diff).
 * Editors remove an item from its row (`canEdit`).
 */
const props = defineProps<{ item: VerifyItem; canEdit?: boolean }>();
const emit = defineEmits<{ open: [ev: Evidence]; remove: [ev: Evidence] }>();
const { t } = useI18n();
const ctx = inject(EDITOR_CTX)!;
const pdf = usePdfStore();
const evidence = computed<Evidence[]>(() => (props.item.type === "claim" ? props.item.evidence : []));
const decisive = computed(() => (props.item.type === "claim" ? props.item.check?.decisive?.address ?? null : null));
const addressOf = evidenceAddressOf;
const selected = ref<string | null>(null);
const chosen = computed(() => evidence.value.find((e) => addressOf(e) === selected.value) ?? null);
const chosenPaper = computed(() => (chosen.value && !isSourceEvidence(chosen.value) ? chosen.value : null));
const chosenSource = computed(() => (chosen.value && isSourceEvidence(chosen.value) ? chosen.value : null));

const api = computed(() => relatedApi(ctx.projectId, { shareToken: ctx.shareToken, guestName: ctx.guestName.value }));
const url = computed(() => (chosenPaper.value ? versionedUrl(api.value.pdfUrl(chosenPaper.value.paper_id), chosenPaper.value.file_id) : null));

function show(e: Evidence) {
    selected.value = addressOf(e);
    if (!isSourceEvidence(e) && e.locator?.page) pdf.openAt(e.paper_id, e.locator.page, { rects: e.locator.rects, quote: e.text ?? undefined });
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
    <ReferenceCardHost>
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
                        <span class="flex min-w-0 items-center gap-1 text-xs font-medium">
                            <component :is="kindIcon(e.kind)" v-if="isSourceEvidence(e)" class="size-3 shrink-0 text-muted-foreground" aria-hidden="true" />
                            <CiteLabel v-if="!isSourceEvidence(e)" :paper-id="e.paper_id" show-uncited />
                            <span class="truncate">{{ evidenceTitle(e) }}</span>
                            <span v-if="e.state === 'lost'" class="shrink-0 rounded-full bg-destructive/10 px-1.5 text-[10px] font-normal text-destructive">{{ t("sources.evidence.lost") }}</span>
                            <span v-else-if="sourceEvidenceChanged(e)" class="shrink-0 rounded-full bg-accent-amber/15 px-1.5 text-[10px] font-normal text-accent-amber">{{ t("sources.evidence.changed") }}</span>
                        </span>
                        <span class="block font-mono text-[11px] text-muted-foreground">
                            {{ evidenceSpan(e, t("sources.evidence.whole")) }}<template v-if="isSourceEvidence(e)"> · v{{ e.version_seq }}</template><template v-else-if="e.locator?.page"> · p. {{ e.locator.page }}</template><template v-if="e.added_via && e.added_via !== 'user'"> · {{ t(`annotations.verification.via.${e.added_via}`) }}</template>
                        </span>
                        <span v-if="e.text && isSourceEvidence(e)" class="mt-0.5 line-clamp-3 block font-mono text-[11px] whitespace-pre-wrap">{{ e.text }}</span>
                        <span v-else-if="e.text && !isSourceEvidence(e)" class="mt-0.5 line-clamp-3 block text-xs" data-evidence-text><CitedText :text="e.text" :citations="e.citations" :paper-id="e.paper_id" :sentence="e.item_key" :claim-id="item.id" /></span>
                    </span>
                    <TooltipButton v-if="isSourceEvidence(e)" variant="ghost" size="icon-xs" :tooltip="t('sources.evidence.open')" @click.stop="emit('open', e)"><Paperclip /></TooltipButton>
                    <TooltipButton v-else variant="ghost" size="icon-xs" :tooltip="t('annotations.claims.openInReader')" @click.stop="emit('open', e)"><BookOpen /></TooltipButton>
                    <TooltipButton v-if="canEdit" variant="ghost" size="icon-xs" :tooltip="t('annotations.claims.removeEvidence')" data-verify-evidence-remove @click.stop="emit('remove', e)" @keydown.enter.stop><Trash2 /></TooltipButton>
                </div>
            </li>
        </ul>
        <p v-else class="px-3 py-2 text-xs text-muted-foreground">{{ t("annotations.verify.noEvidence") }}</p>
        <div v-if="chosenSource" class="mt-1 flex min-h-0 flex-1 flex-col">
            <SourceEvidenceView :key="chosenSource.address" :evidence="chosenSource" />
        </div>
        <div v-else class="mt-1 flex min-h-0 flex-1 flex-col" data-verify-pdf>
            <PaperPdf v-if="chosenPaper && url" :key="chosenPaper.paper_id" :paper-id="chosenPaper.paper_id" :label="chosenPaper.paper_ref" :url="url" :active="true" />
            <p v-else-if="chosenPaper" class="p-4 text-xs text-muted-foreground">{{ t("annotations.verify.noPdf") }}</p>
        </div>
    </section>
    </ReferenceCardHost>
</template>
