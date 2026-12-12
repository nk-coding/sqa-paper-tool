<script setup lang="ts">
/** Error / warning / bad-box counts with their icons (problems bar, status pill). */
import { useI18n } from "vue-i18n";
import { SeverityIcon } from "./severity";

defineProps<{ counts: { errors: number; warnings: number; badboxes?: number } }>();
const { t } = useI18n();
</script>

<template>
    <span class="flex items-center gap-2 tabular-nums">
        <span class="flex items-center gap-1" :aria-label="t('editor.problems.errors', { n: counts.errors })">
            <SeverityIcon severity="error" />{{ counts.errors }}
        </span>
        <span class="flex items-center gap-1" :aria-label="t('editor.problems.warnings', { n: counts.warnings })">
            <SeverityIcon severity="warning" />{{ counts.warnings }}
        </span>
        <span v-if="counts.badboxes !== undefined" class="flex items-center gap-1" :aria-label="t('editor.problems.badboxes', { n: counts.badboxes })">
            <SeverityIcon severity="badbox" />{{ counts.badboxes }}
        </span>
    </span>
</template>
