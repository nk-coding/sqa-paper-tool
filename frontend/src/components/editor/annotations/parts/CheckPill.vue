<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Bot, LoaderCircle } from "@lucide/vue";
import { checkLook, type CheckShown } from "@/lib/annotations/review";

/** The link checker's verdict as a pill (bot icon: a machine judgement, not a person's); a turning
 *  icon while the claim is being checked again after an edit. */
defineProps<{ verdict: CheckShown }>();
const { t } = useI18n();
</script>

<template>
    <span class="inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[11px] whitespace-nowrap" :class="checkLook(verdict).pill" :data-check="verdict">
        <LoaderCircle v-if="verdict === 'rechecking'" class="size-3 animate-spin motion-reduce:animate-none" aria-hidden="true" />
        <Bot v-else class="size-3" aria-hidden="true" />{{ t("annotations.verification.checker") }}: {{ t(`annotations.verification.check.${verdict}`) }}
    </span>
</template>
