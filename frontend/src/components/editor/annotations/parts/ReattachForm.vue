<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import type { PickedPassage, Reattach } from "@/lib/annotations/reattach";
import QuoteText from "./QuoteText.vue";

/**
 * Re-attaching an annotation: the original quote next to the passage selected in the editor
 * (a hint until there is one); confirm moves the annotation there.
 */
defineProps<{ target: Reattach; picked: PickedPassage | null; busy?: boolean }>();
const emit = defineEmits<{ confirm: []; cancel: [] }>();
const { t } = useI18n();
</script>

<template>
    <form data-reattach-form class="space-y-2 rounded-md bg-panel-header/60 p-2" @submit.prevent="emit('confirm')">
        <p class="text-xs font-medium">{{ t("annotations.anchor.title") }}</p>
        <div class="space-y-2">
            <div class="min-w-0 space-y-1">
                <p class="truncate text-[11px] text-muted-foreground">{{ t("annotations.anchor.original") }} · {{ target.path }}</p>
                <QuoteText :text="target.quote" :lines="3" />
            </div>
            <div class="min-w-0 space-y-1">
                <p class="truncate text-[11px] text-muted-foreground">{{ t("annotations.anchor.new") }}<template v-if="picked"> · {{ picked.path }}</template></p>
                <QuoteText v-if="picked" :text="picked.quote" :lines="3" />
                <p v-else class="text-xs text-muted-foreground">{{ t("annotations.anchor.selectHint") }}</p>
            </div>
        </div>
        <div class="flex justify-end gap-1.5">
            <Button type="button" variant="ghost" size="xs" @click="emit('cancel')">{{ t("annotations.common.cancel") }}</Button>
            <Button type="submit" size="xs" :disabled="!picked || busy">{{ t("annotations.anchor.attachHere") }}</Button>
        </div>
    </form>
</template>
