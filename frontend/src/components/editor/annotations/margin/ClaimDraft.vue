<script setup lang="ts">
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import type { Draft } from "@/lib/annotations/store";
import { claimFormDefaults, parseKeys } from "@/lib/annotations/scan";
import type { ClaimContext, ClaimKind } from "@/lib/annotations/types";
import { relRange } from "../editor/rel";
import { useClaimActions } from "../claimActions";
import DraftForm from "../parts/DraftForm.vue";
import QuoteText from "../parts/QuoteText.vue";
import type { useAnnotations } from "../useAnnotations";

/**
 * "Link claim…" on a selection. The form starts from GET /claims/context: cites in (or around)
 * the selection make it a citation claim with the keys filled in (optionally anchored on the
 * whole sentence), and saving suggests evidence from those papers.
 */
const props = defineProps<{ draft: Draft; a: ReturnType<typeof useAnnotations> }>();
const { t } = useI18n();
const { ctx, store, busy, run } = props.a;
const { claimsApi, created } = useClaimActions(props.a);

const KINDS: ClaimKind[] = ["free", "citation"];
const kind = ref<ClaimKind>("free");
const keysText = ref("");
const context = ref<ClaimContext | null>(null);
const wholeSentence = ref(false);

function applyDefaults(c: ClaimContext | null) {
    context.value = c;
    const d = claimFormDefaults(c);
    [kind.value, keysText.value, wholeSentence.value] = [d.kind, d.keys, d.offerSentence];
}

watch(() => props.draft, async (d) => {
    applyDefaults(null);
    const c = await run("context", () => claimsApi().context(d.range.file_id, d.range.start, d.range.end));
    if (store.draft === d) applyDefaults(c ?? null);
}, { immediate: true });

/** The selection, or its whole sentence when the cite sits outside it and the user keeps that. */
function draftRange(d: Draft) {
    const c = context.value;
    if (!wholeSentence.value || !c) return d.range;
    return relRange(ctx.getYText(d.range.file_id), d.range.file_id, c.sentence_start, c.sentence_end);
}

async function save() {
    const d = props.draft;
    const keys = kind.value === "citation" ? parseKeys(keysText.value) : [];
    const c = await run("create", () => claimsApi().create(draftRange(d), kind.value, keys.length ? keys : undefined));
    if (c) store.draft = null;
    await created(c);
}
</script>

<template>
    <DraftForm
        :draft="draft"
        :title="t('annotations.claims.new')"
        :busy="busy === 'create' || busy === 'context'"
        :submit-label="kind === 'citation' ? t('annotations.claims.saveAndSuggest') : undefined"
        @submit="save"
        @cancel="store.draft = null"
    >
        <template #quote><QuoteText :text="wholeSentence && context ? context.sentence : draft.quote" :lines="3" /></template>
        <label v-if="context?.source === 'sentence'" class="flex items-center gap-1.5 text-xs"><Switch v-model="wholeSentence" />{{ t("annotations.claims.wholeSentence") }}</label>
        <div class="flex items-center gap-1.5">
            <Select v-model="kind">
                <SelectTrigger size="xs" class="text-xs" :aria-label="t('annotations.claims.kind')" :data-claim-kind="kind"><SelectValue /></SelectTrigger>
                <SelectContent>
                    <SelectItem v-for="k in KINDS" :key="k" :value="k" class="text-xs">{{ t(`annotations.claims.kinds.${k}`) }}</SelectItem>
                </SelectContent>
            </Select>
            <Input v-if="kind === 'citation'" v-model="keysText" class="h-7 min-w-0 flex-1 font-mono text-xs md:text-xs" :placeholder="t('annotations.claims.citeKeys')" :aria-label="t('annotations.claims.citeKeys')" />
        </div>
        <p v-if="kind === 'citation'" class="text-[11px] text-muted-foreground">
            {{ context?.cite_keys.length ? t("annotations.claims.detected") : t("annotations.claims.noCites") }}
        </p>
    </DraftForm>
</template>
