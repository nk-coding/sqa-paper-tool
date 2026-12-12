<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import type { Draft } from "@/lib/annotations/store";
import QuoteText from "./QuoteText.vue";

/** "New comment / claim / suggestion" for a selection (a margin card): the quote, the fields, save/cancel (Esc). */
defineProps<{ draft: Draft; title: string; disabled?: boolean; busy?: boolean; submitLabel?: string }>();
const emit = defineEmits<{ submit: []; cancel: [] }>();
const { t } = useI18n();
</script>

<template>
    <form class="space-y-2" @submit.prevent="emit('submit')" @keydown.esc="emit('cancel')">
        <p class="text-xs font-medium">{{ title }}</p>
        <slot name="quote"><QuoteText :text="draft.quote" :lines="3" /></slot>
        <slot />
        <div class="flex justify-end gap-1.5">
            <Button type="button" variant="ghost" size="xs" @click="emit('cancel')">{{ t("annotations.common.cancel") }}</Button>
            <Button type="submit" size="xs" :disabled="disabled || busy">{{ submitLabel || t("annotations.common.save") }}</Button>
        </div>
    </form>
</template>
