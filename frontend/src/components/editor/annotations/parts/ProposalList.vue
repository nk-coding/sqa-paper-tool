<script setup lang="ts">
/**
 * Passages proposed as evidence of a claim (ADR 12 §6): what the search in a cited work found for the
 * sentence that cited it. One row per passage (address, page, score, its text, the judge's reason);
 * *Add as evidence* links it, *Dismiss* drops it for good (commenters and up, never guests); the claims
 * event then reloads the card. A row opens the passage in the reader. Claim cards and the Claims area
 * show it beside the checker's own proposal.
 */
import { computed, inject, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { Plus, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { EDITOR_CTX } from "@/components/editor/context";
import { createAnnotationsApi } from "@/lib/annotations/api";
import { rightsOf } from "@/lib/annotations/roles";
import { errorText } from "@/lib/api";
import type { Claim } from "@/lib/annotations/types";
import type { EvidenceProposal } from "@/lib/citedQuotes";

const props = defineProps<{ claim: Claim }>();
const { t } = useI18n();
const ctx = inject(EDITOR_CTX, null);
const router = useRouter();
const busy = ref<number | null>(null);
const gone = ref(new Set<number>());
const error = ref<string | null>(null);

const proposals = computed(() => {
    const linked = new Set(props.claim.evidence.map((e) => e.address));
    return (props.claim.proposals ?? []).filter((p) => !gone.value.has(p.id) && !linked.has(p.address));
});
const canAct = computed(() => !!ctx && !ctx.shareToken && rightsOf(ctx.role.value).comment);

async function run(p: EvidenceProposal, fn: (api: ReturnType<typeof createAnnotationsApi>) => Promise<unknown>) {
    if (!ctx) return;
    busy.value = p.id;
    error.value = null;
    try {
        await fn(createAnnotationsApi(ctx));
        gone.value = new Set([...gone.value, p.id]);
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = null;
    }
}
const accept = (p: EvidenceProposal) => run(p, (api) => api.claims.addEvidence(props.claim.id, p.paper_id, p.item_key));
const dismiss = (p: EvidenceProposal) => run(p, (api) => api.claims.dismissCitedProposal(props.claim.id, p.id));

function open(p: EvidenceProposal) {
    if (!ctx || !router) return;
    void router.push({ path: `/p/${encodeURIComponent(ctx.projectId)}/related/${encodeURIComponent(p.paper_id)}`, query: { item: p.item_key } });
}
</script>

<template>
    <div v-if="proposals.length" class="space-y-1 rounded-md bg-muted/60 px-2 py-1.5 text-xs" data-claim-proposals>
        <p class="font-medium">{{ t("annotations.claims.proposals.title", { n: proposals.length }) }}</p>
        <ul class="divide-y divide-border">
            <li v-for="p in proposals" :key="p.id" class="flex items-start gap-1.5 py-1" :data-proposal-row="p.address">
                <button type="button" class="block min-w-0 flex-1 text-left hover:underline" data-proposal-open @click="open(p)">
                    <span class="block truncate font-mono text-[11px] text-muted-foreground">{{ p.address }}<template v-if="p.locator?.page"> · {{ t("annotations.verification.proposal.page", { n: p.locator.page }) }}</template></span>
                    <span v-if="p.text" class="line-clamp-3 italic">“{{ p.text }}”</span>
                    <span v-if="p.reason" class="block text-muted-foreground">{{ p.reason }}</span>
                    <span class="block truncate text-[11px] text-muted-foreground">{{ t("annotations.claims.proposals.from", { address: p.cited_from }) }}</span>
                </button>
                <template v-if="canAct">
                    <TooltipButton variant="ghost" size="icon-xs" :disabled="busy === p.id" :tooltip="t('annotations.verification.proposal.add')" data-proposal-accept @click="accept(p)"><Plus /></TooltipButton>
                    <TooltipButton variant="ghost" size="icon-xs" :disabled="busy === p.id" :tooltip="t('annotations.claims.proposals.dismiss')" data-proposal-dismiss @click="dismiss(p)"><X /></TooltipButton>
                </template>
            </li>
        </ul>
        <p v-if="error" class="text-destructive">{{ error }}</p>
    </div>
</template>
