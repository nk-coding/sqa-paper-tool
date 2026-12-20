<script setup lang="ts">
/**
 * The checker's proposed evidence on a partly claim (docs/guide/verifying-claims.md, "Proposed
 * evidence"): an item of a cited paper that, together with the linked evidence, supports the
 * sentence, with its passage and the checker's reason. Members from the commenter role up add it
 * (ordinary add evidence) or dismiss it (never proposed again); the claims event then reloads the
 * card. Hidden once the item is linked, the check is stale or a person verified the claim.
 */
import { computed, inject, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { Plus, X } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { EDITOR_CTX } from "@/components/editor/context";
import { createAnnotationsApi } from "@/lib/annotations/api";
import { rightsOf } from "@/lib/annotations/roles";
import { errorText } from "@/lib/api";
import type { Claim } from "@/lib/annotations/types";

const props = defineProps<{ claim: Claim }>();
const { t } = useI18n();
const ctx = inject(EDITOR_CTX, null);
const router = useRouter();
const busy = ref(false);
const error = ref<string | null>(null);

const proposal = computed(() => {
    const c = props.claim.check;
    const p = c?.proposal;
    if (!p || c.stale || c.verdict !== "partly" || props.claim.review?.status === "verified") return null;
    return props.claim.evidence.some((e) => e.address === p.address) ? null : p;
});
const canAct = computed(() => !!ctx && !ctx.shareToken && rightsOf(ctx.role.value).comment);

async function run(fn: (api: ReturnType<typeof createAnnotationsApi>) => Promise<unknown>) {
    if (!ctx) return;
    busy.value = true;
    error.value = null;
    try {
        await fn(createAnnotationsApi(ctx));
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
const add = () => run((api) => api.claims.addEvidence(props.claim.id, proposal.value!.address));
const dismiss = () => run((api) => api.claims.dismissProposal(props.claim.id));

function openItem() {
    const p = proposal.value;
    if (!p || !ctx || !router) return;
    const base = ctx.shareToken ? `/s/${encodeURIComponent(ctx.shareToken)}` : `/p/${encodeURIComponent(ctx.projectId)}`;
    void router.push({ path: `${base}/related/${encodeURIComponent(p.paper_id)}`, query: { item: p.item_key } });
}
</script>

<template>
    <div v-if="proposal" class="space-y-1 rounded-md bg-muted/60 px-2 py-1.5 text-xs" data-check-proposal>
        <p class="font-medium">{{ t("annotations.verification.proposal.title") }}</p>
        <button type="button" class="block w-full min-w-0 text-left hover:underline" data-proposal-open @click="openItem">
            <span class="block truncate font-mono text-[11px] text-muted-foreground">{{ proposal.address }}<template v-if="proposal.page"> · {{ t("annotations.verification.proposal.page", { n: proposal.page }) }}</template></span>
            <span v-if="proposal.quote" class="line-clamp-3 italic">“{{ proposal.quote }}”</span>
        </button>
        <p v-if="proposal.rationale" class="text-muted-foreground">{{ proposal.rationale }}</p>
        <div v-if="canAct" class="flex flex-wrap gap-1.5 pt-0.5">
            <Button variant="outline" size="xs" :disabled="busy" data-proposal="add" @click="add"><Plus />{{ t("annotations.verification.proposal.add") }}</Button>
            <Button variant="ghost" size="xs" :disabled="busy" data-proposal="dismiss" @click="dismiss"><X />{{ t("annotations.verification.proposal.dismiss") }}</Button>
        </div>
        <p v-if="error" class="text-destructive">{{ error }}</p>
    </div>
</template>
