<script setup lang="ts">
/** The drafts a PDF selection offers (comment, link claim, suggest edit, needs evidence), as the editor's selection menu. */
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import type { DraftKind } from "@/lib/annotations/store";
import KindIcon from "../annotations/margin/KindIcon.vue";

defineProps<{ kinds: readonly DraftKind[] }>();
const emit = defineEmits<{ pick: [kind: DraftKind] }>();
const { t } = useI18n();
const KIND_ICON = { comment: "thread", claim: "claim", suggest: "suggestion", needsEvidence: "needsEvidence" } as const;
</script>

<template>
    <Button v-for="k in kinds" :key="k" size="xs" variant="ghost" :data-pdf-draft="k" @click="emit('pick', k)">
        <KindIcon :kind="KIND_ICON[k]" />
        {{ t(`annotations.menu.${k}`) }}
    </Button>
</template>
