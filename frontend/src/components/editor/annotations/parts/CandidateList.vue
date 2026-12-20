<script setup lang="ts">
/**
 * The evidence "Suggest evidence" found for a claim: one row per candidate with its score; a row opens
 * the item in the reader, "Add as evidence" links it (editors). Claim cards and the Claims area share it.
 */
import { useI18n } from "vue-i18n";
import type { EvidenceCandidate } from "@/lib/annotations/types";
import EvidenceRow from "./EvidenceRow.vue";

defineProps<{ candidates: EvidenceCandidate[]; canEdit: boolean }>();
const emit = defineEmits<{ open: [paperId: string | null, paperRef: string, itemKey: string]; add: [paperRef: string, itemKey: string] }>();
const { t } = useI18n();
</script>

<template>
    <div class="rounded-md bg-panel-header px-2 py-1" data-claim-candidates>
        <p class="text-[11px] font-medium text-muted-foreground">{{ t("annotations.claims.candidates", { n: candidates.length }) }}</p>
        <ul class="divide-y divide-border">
            <EvidenceRow
                v-for="c in candidates"
                :key="c.paper_ref + c.item_key"
                mode="candidate"
                :paper-id="c.paper_id"
                :paper-ref="c.paper_ref"
                :item-key="c.item_key"
                :text="c.text"
                :title="c.title"
                :score="c.score"
                :can-edit="canEdit"
                @open="emit('open', c.paper_id ?? null, c.paper_ref, c.item_key)"
                @add="emit('add', c.paper_ref, c.item_key)"
            />
        </ul>
    </div>
</template>
