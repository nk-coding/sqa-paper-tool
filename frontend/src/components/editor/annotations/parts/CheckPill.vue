<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Bot } from "@lucide/vue";
import { checkLook } from "@/lib/annotations/review";
import type { CheckVerdict } from "@/lib/annotations/types";

/** The link checker's verdict as a pill (bot icon: a machine judgement, not a person's). */
defineProps<{ verdict: CheckVerdict | "pending" }>();
const { t } = useI18n();
</script>

<template>
    <span class="inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[11px] whitespace-nowrap" :class="checkLook(verdict).pill" :data-check="verdict">
        <Bot class="size-3" aria-hidden="true" />{{ t("annotations.verification.checker") }}: {{ t(`annotations.verification.check.${verdict}`) }}
    </span>
</template>
