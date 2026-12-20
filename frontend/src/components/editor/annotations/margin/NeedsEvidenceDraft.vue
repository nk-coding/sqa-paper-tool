<script setup lang="ts">
import { nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import type { Draft } from "@/lib/annotations/store";
import DraftForm from "../parts/DraftForm.vue";
import type { useAnnotations } from "../useAnnotations";

/**
 * "Needs evidence" for a selection (docs/develop/claim-verification.md "Needs-evidence marks"): an optional
 * note, then the passage is marked and listed in Verify until claims with evidence cover it. The card says
 * so (or that it was marked already) until OK or Esc; the mark itself shows in Verify, not in the margin.
 */
const props = defineProps<{ draft: Draft; a: ReturnType<typeof useAnnotations> }>();
const { t } = useI18n();
const { store, busy, run } = props.a;

const note = ref("");
const done = ref<"done" | "existing" | null>(null);
const box = ref<HTMLElement | null>(null);
watch(() => props.draft, () => {
    note.value = "";
    done.value = null;
}, { immediate: true });

async function save() {
    const made = await run("create", () => store.api().verify.markNeedsEvidence(props.draft.range, note.value.trim()));
    if (!made) return;
    done.value = made.existing ? "existing" : "done";
    await nextTick();
    box.value?.querySelector("button")?.focus({ preventScroll: true }); // Enter or Esc closes the card
}
</script>

<template>
    <div v-if="done" ref="box" class="space-y-2" data-needs-evidence-done @keydown.esc="store.draft = null">
        <p class="text-xs">{{ t(`annotations.needsEvidence.${done}`) }}</p>
        <div class="flex justify-end">
            <Button size="xs" @click="store.draft = null">{{ t("annotations.needsEvidence.ok") }}</Button>
        </div>
    </div>
    <DraftForm
        v-else
        :draft="draft"
        :title="t('annotations.needsEvidence.new')"
        :submit-label="t('annotations.needsEvidence.submit')"
        :busy="busy === 'create'"
        @submit="save"
        @cancel="store.draft = null"
    >
        <Textarea v-model="note" rows="2" maxlength="2000" class="resize-none text-xs md:text-xs" :placeholder="t('annotations.needsEvidence.note')" :aria-label="t('annotations.needsEvidence.note')" @keydown.ctrl.enter="save" @keydown.meta.enter="save" />
    </DraftForm>
</template>
