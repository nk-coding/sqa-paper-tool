<script setup lang="ts">
/**
 * One source span as evidence of a claim (claim cards): kind icon, the source's
 * name and the span (`L10-L42 · v3`), *changed* (a newer version changed the span) or *lost* (it could
 * not follow), the cited text; "open in viewer" and, for editors, remove.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Paperclip, Trash2 } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import type { SourceEvidence } from "@/lib/annotations/types";
import { sourceEvidenceChanged } from "@/lib/sources/evidence";
import { kindIcon } from "./kinds";
import SourceName from "./SourceName.vue";

const props = defineProps<{ evidence: SourceEvidence; canEdit: boolean }>();
const emit = defineEmits<{ open: []; remove: [] }>();
const { t } = useI18n();
const changed = computed(() => sourceEvidenceChanged(props.evidence));
</script>

<template>
    <li class="group flex items-start gap-2 py-1 text-xs" :data-source-evidence="evidence.address">
        <button type="button" class="min-w-0 flex-1 text-left" @click="emit('open')">
            <p class="flex min-w-0 items-center gap-1 text-muted-foreground">
                <component :is="kindIcon(evidence.kind)" class="size-3 shrink-0" aria-hidden="true" />
                <SourceName :source="evidence" class="min-w-0" />
                <span class="shrink-0 font-mono">· {{ evidence.selector || t("sources.evidence.whole") }} · v{{ evidence.version_seq }}</span>
                <span v-if="evidence.state === 'lost'" class="shrink-0 rounded-full bg-destructive/10 px-1.5 text-[10px] text-destructive">{{ t("sources.evidence.lost") }}</span>
                <span v-else-if="changed" class="shrink-0 rounded-full bg-accent-amber/15 px-1.5 text-[10px] text-accent-amber">{{ t("sources.evidence.changed") }}</span>
            </p>
            <p v-if="evidence.text" class="line-clamp-3 font-mono text-[11px] leading-snug whitespace-pre-wrap">{{ evidence.text }}</p>
        </button>
        <TooltipButton variant="ghost" size="icon-xs" :tooltip="t('sources.evidence.open')" @click="emit('open')"><Paperclip /></TooltipButton>
        <TooltipButton v-if="canEdit" variant="ghost" size="icon-xs" class="opacity-0 group-hover:opacity-100 phone:opacity-100 focus-visible:opacity-100" :tooltip="t('annotations.claims.removeEvidence')" @click="emit('remove')"><Trash2 /></TooltipButton>
    </li>
</template>
