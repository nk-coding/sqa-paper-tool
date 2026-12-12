<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { claimTone } from "@/lib/annotations/status";
import type { ClaimStatus } from "@/lib/annotations/types";

/** A claim's status as a tinted pill (mpa badge rule, like StateBadge). */
defineProps<{ status: ClaimStatus }>();
const { t } = useI18n();
</script>

<template>
    <span class="inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap" :class="claimTone(status).pill">
        {{ t(`annotations.status.${status}`) }}
    </span>
</template>
