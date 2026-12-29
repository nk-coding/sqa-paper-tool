<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Pencil } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import type { Draft } from "@/lib/annotations/store";
import { citeCommand } from "@/lib/annotations/display";
import { claimFormDefaults, claimKindOf, parseKeys } from "@/lib/annotations/scan";
import type { ClaimContext } from "@/lib/annotations/types";
import { relRange } from "../editor/rel";
import { useClaimActions } from "../claimActions";
import DraftForm from "../parts/DraftForm.vue";
import QuoteText from "../parts/QuoteText.vue";
import type { useAnnotations } from "../useAnnotations";

/**
 * "Link claim…" on a selection. What the claim cites is read off the text (GET /claims/context: the cites
 * in the selection, else in its sentence, which then is offered as the passage) and shown as one line; the
 * pencil turns that line into a field. Saving suggests evidence, from the cited papers if there are any.
 */
const props = defineProps<{ draft: Draft; a: ReturnType<typeof useAnnotations> }>();
const { t } = useI18n();
const { ctx, store, busy, run } = props.a;
const { claimsApi, created } = useClaimActions(props.a);

const keysText = ref("");
const editing = ref(false);
const form = ref<InstanceType<typeof DraftForm> | null>(null);
const context = ref<ClaimContext | null>(null);
const wholeSentence = ref(false);
const keys = computed(() => parseKeys(keysText.value));

function applyDefaults(c: ClaimContext | null) {
    context.value = c;
    const d = claimFormDefaults(c);
    [keysText.value, wholeSentence.value] = [d.keys, d.offerSentence];
}

watch(() => props.draft, async (d) => {
    editing.value = false;
    applyDefaults(null);
    const c = await run("context", () => claimsApi().context(d.range.file_id, d.range.start, d.range.end));
    if (store.draft === d) applyDefaults(c ?? null);
}, { immediate: true });

async function edit() {
    editing.value = true;
    await nextTick();
    form.value?.$el.querySelector("[data-claim-cites-input]")?.focus();
}

/** The selection, or its whole sentence when the cite sits outside it and the user keeps that. */
function draftRange(d: Draft) {
    const c = context.value;
    if (!wholeSentence.value || !c) return d.range;
    return relRange(ctx.getYText(d.range.file_id), d.range.file_id, c.sentence_start, c.sentence_end);
}

async function save() {
    const d = props.draft;
    const cites = claimKindOf(context.value || editing.value ? keysText.value : null);
    const c = await run("create", () => claimsApi().create(draftRange(d), cites.kind, cites.keys));
    if (c) store.draft = null;
    await created(c);
}
</script>

<template>
    <DraftForm
        ref="form"
        :draft="draft"
        :title="t('annotations.claims.new')"
        :busy="busy === 'create' || busy === 'context'"
        :submit-label="t('annotations.claims.saveAndSuggest')"
        @submit="save"
        @cancel="store.draft = null"
    >
        <template #quote><QuoteText :text="wholeSentence && context ? context.sentence : draft.quote" :lines="3" /></template>
        <label v-if="context?.source === 'sentence'" class="flex items-center gap-1.5 text-xs"><Switch v-model="wholeSentence" />{{ t("annotations.claims.wholeSentence") }}</label>
        <Input v-if="editing" v-model="keysText" class="h-7 font-mono text-xs md:text-xs" :placeholder="t('annotations.claims.citeKeys')" :aria-label="t('annotations.claims.citeKeys')" data-claim-cites-input />
        <div v-else class="flex min-w-0 items-center gap-1 text-xs text-muted-foreground" data-claim-cites>
            <span v-if="keys.length" class="min-w-0 truncate font-mono text-[11px]">{{ citeCommand(keys) }}</span>
            <span v-else-if="context" class="min-w-0 truncate">{{ t("annotations.claims.citesNothing") }}</span>
            <TooltipButton type="button" variant="ghost" size="icon-xs" class="shrink-0" :disabled="busy === 'context'" :tooltip="t('annotations.claims.editCites')" data-claim-cites-edit @click="edit"><Pencil /></TooltipButton>
        </div>
    </DraftForm>
</template>
