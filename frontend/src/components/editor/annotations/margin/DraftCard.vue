<script setup lang="ts">
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import MentionTextarea from "../parts/MentionTextarea.vue";
import type { Draft } from "@/lib/annotations/store";
import DraftForm from "../parts/DraftForm.vue";
import type { useAnnotations } from "../useAnnotations";
import ClaimDraft from "./ClaimDraft.vue";
import NeedsEvidenceDraft from "./NeedsEvidenceDraft.vue";

/**
 * The new-item card the selection menu opens at the selection's line: a comment, a claim
 * (ClaimDraft), a suggested edit or a needs-evidence mark (NeedsEvidenceDraft). Saving focuses the new
 * item's card.
 */
const props = defineProps<{ draft: Draft; a: ReturnType<typeof useAnnotations> }>();
const { t } = useI18n();
const { store, busy, run } = props.a;

const text = ref("");
const rationale = ref("");
watch(() => props.draft, (d) => {
    text.value = d.kind === "suggest" ? d.quote : "";
    rationale.value = "";
}, { immediate: true });

async function saveComment() {
    const d = props.draft;
    if (!text.value.trim()) return;
    const made = await run("create", () => store.api().threads.create(d.range, text.value.trim()));
    if (!made) return;
    store.draft = null;
    await store.reload("threads");
    store.focusItem("thread", made.id, false);
}

async function saveSuggestion() {
    const d = props.draft;
    const made = await run("create", () => store.api().suggestions.create(d.range, text.value, rationale.value || undefined));
    if (!made) return;
    store.draft = null;
    await store.reload("suggestions");
    store.focusItem("suggestion", made.id, false);
}
</script>

<template>
    <ClaimDraft v-if="draft.kind === 'claim'" :draft="draft" :a="a" />
    <NeedsEvidenceDraft v-else-if="draft.kind === 'needsEvidence'" :draft="draft" :a="a" />
    <DraftForm
        v-else-if="draft.kind === 'comment'"
        :draft="draft"
        :title="t('annotations.comments.new')"
        :disabled="!text.trim()"
        :busy="busy === 'create'"
        @submit="saveComment"
        @cancel="store.draft = null"
    >
        <MentionTextarea v-model="text" rows="3" class="resize-none text-xs md:text-xs" :placeholder="t('annotations.comments.placeholder')" @keydown.ctrl.enter="saveComment" @keydown.meta.enter="saveComment" />
    </DraftForm>
    <DraftForm
        v-else
        :draft="draft"
        :title="t('annotations.review.new')"
        :disabled="text === draft.quote"
        :busy="busy === 'create'"
        @submit="saveSuggestion"
        @cancel="store.draft = null"
    >
        <Textarea v-model="text" rows="3" class="font-mono text-xs md:text-xs" :aria-label="t('annotations.review.replacement')" />
        <Input v-model="rationale" class="h-7 text-xs md:text-xs" :placeholder="t('annotations.review.rationale')" />
    </DraftForm>
</template>
