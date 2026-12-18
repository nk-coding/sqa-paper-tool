<script setup lang="ts">
/**
 * The small floating bar over a text selection in the PDF: "Zum Chat
 * hinzufügen" (+ "Zitat kopieren"). Positioned by the viewer (absolute, in the
 * viewer's own coordinates); `mousedown.prevent` keeps the selection alive
 * while a button is pressed. The default slot puts further actions first (the
 * writing editor's PDF: comment, link claim, suggest edit).
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, Copy, MessageSquarePlus } from "@lucide/vue";
import { Button } from "@/components/ui/button";

withDefaults(
    defineProps<{
        /** Left/top of the bar inside the viewer, px. */
        x: number;
        y: number;
        /** The side of the selection the bar is on (the direction it grows out of). */
        side?: "top" | "bottom";
        /** Offer "Zum Chat hinzufügen" (not for staff users without the chat, §10). */
        canAdd?: boolean;
    }>(),
    { canAdd: true, side: "bottom" },
);

const emit = defineEmits<{
    add: [];
    copy: [];
}>();

const { t } = useI18n();
const copied = ref(false);

function onCopy() {
    emit("copy");
    copied.value = true;
    window.setTimeout(() => (copied.value = false), 1200);
}
</script>

<template>
    <div
        data-selection-popover
        :data-side="side"
        class="motion-anchored absolute z-(--z-popover) flex items-center gap-0.5 rounded-md border bg-popover p-0.5 text-popover-foreground shadow-md"
        :style="{ left: `${x}px`, top: `${y}px` }"
        @mousedown.prevent
        @pointerdown.stop
    >
        <slot />
        <Button v-if="canAdd" size="xs" variant="ghost" @click="emit('add')">
            <MessageSquarePlus />
            {{ t("pdf.selection.addToChat") }}
        </Button>
        <Button size="xs" variant="ghost" :aria-label="t('pdf.selection.copy')" @click="onCopy">
            <Check v-if="copied" />
            <Copy v-else />
            {{ copied ? t("pdf.selection.copied") : t("pdf.selection.copy") }}
        </Button>
    </div>
</template>
