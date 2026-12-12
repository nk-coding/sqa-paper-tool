<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { CheckCheck, Link2 } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { TooltipHint } from "@/components/ui/tooltip";
import { confidencePct } from "@/lib/annotations/reattach";
import type { Anchor } from "@/lib/annotations/types";

/**
 * Where an annotation stands when its text moved: fuzzy anchors show an "approximate position"
 * pill with "Confirm position"; fuzzy and orphaned ones offer "Re-attach" (pick a new passage).
 * Nothing for anchors in place.
 */
defineProps<{ anchor: Anchor; canFix: boolean; busy?: boolean }>();
const emit = defineEmits<{ reattach: []; confirm: [] }>();
const { t } = useI18n();
</script>

<template>
    <div v-if="anchor.state !== 'ok'" class="flex flex-wrap items-center gap-1.5">
        <TooltipHint v-if="anchor.state === 'fuzzy'" :text="t('annotations.anchor.fuzzyHint')">
            <span tabindex="0" class="inline-flex items-center rounded-md bg-accent-amber/15 px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap text-accent-amber">
                {{ t("annotations.anchor.fuzzy", { pct: confidencePct(anchor) }) }}
            </span>
        </TooltipHint>
        <template v-if="canFix">
            <Button v-if="anchor.state === 'fuzzy'" variant="outline" size="xs" :disabled="busy" @click="emit('confirm')">
                <CheckCheck />{{ t("annotations.anchor.confirm") }}
            </Button>
            <Button variant="outline" size="xs" :disabled="busy" @click="emit('reattach')">
                <Link2 />{{ t("annotations.anchor.reattach") }}
            </Button>
        </template>
    </div>
</template>
