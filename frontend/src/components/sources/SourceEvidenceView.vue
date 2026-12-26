<script setup lang="ts">
/**
 * Verify's evidence pane for a source span (ADR 2 §11): the kind's viewer at the cited version with the
 * span marked; for evidence a newer version changed, the diff from `prev_version` (its span amber) to
 * now (blue), switchable to the current text; lost evidence shows the version it stays pinned to.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import Segmented from "@/components/editor/shell/Segmented.vue";
import type { SourceEvidence } from "@/lib/annotations/types";
import { sourceEvidenceChanged } from "@/lib/sources/evidence";
import type { SourceBrief } from "@/lib/sources/types";
import { useSources } from "./context";
import SourceStage from "./SourceStage.vue";

const props = defineProps<{ evidence: SourceEvidence }>();
const { t } = useI18n();
const { ctx, store } = useSources();
const changed = computed(() => sourceEvidenceChanged(props.evidence));
const show = ref<"diff" | "now">("diff");
watch(() => props.evidence.address, () => (show.value = "diff"));
const VIEWS = computed(() => [
    { value: "diff" as const, label: t("sources.evidence.diff") },
    { value: "now" as const, label: t("sources.evidence.now") },
]);

/** The listed source, or one made from the evidence (a removed or not yet listed source). */
const source = computed<SourceBrief>(() => {
    const e = props.evidence;
    return store.byKey(e.source_key) ?? {
        id: e.source_id, key: e.source_key, kind: e.kind, format: e.format, name: e.name, detail: e.detail, origin: "", path: e.path, url: null,
        confidential: e.confidential, confidential_locked: false, head: null, address: e.address,
        citations: { current: 0, lost: 0, claims: 0 }, fetch: null, created_via: "", created_at: "", updated_at: "",
    };
});
const head = computed(() => source.value.head?.version === props.evidence.version);
</script>

<template>
    <div class="flex min-h-0 flex-1 flex-col" data-verify-source>
        <div v-if="changed || evidence.state === 'lost' || evidence.removed" class="flex shrink-0 items-center gap-2 px-3 py-1 text-[11px]">
            <span v-if="evidence.removed" class="text-destructive">{{ t("sources.evidence.removedHint") }}</span>
            <span v-else-if="evidence.state === 'lost'" class="text-destructive">{{ t("sources.evidence.lostHint", { v: evidence.version_seq }) }}</span>
            <template v-else>
                <span class="text-accent-amber">{{ t("sources.evidence.changedHint") }}</span>
                <Segmented v-model="show" size="row" class="ml-auto" :options="VIEWS" :label="t('sources.evidence.changed')" data-verify-source-diff />
            </template>
        </div>
        <div class="min-h-0 flex-1">
            <SourceStage
                v-if="ctx.api.value"
                :api="ctx.api.value"
                :source="source"
                :version="evidence.version"
                :head="head"
                :selector="evidence.selector"
                mode="focus"
                :compare="changed && show === 'diff' ? evidence.prev_version : null"
                :compare-selector="evidence.prev_selector"
            />
        </div>
    </div>
</template>
