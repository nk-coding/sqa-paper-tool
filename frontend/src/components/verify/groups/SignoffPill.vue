<script setup lang="ts">
import { computed, type Component } from "vue";
import { useI18n } from "vue-i18n";
import { Shield, ShieldAlert, ShieldCheck } from "@lucide/vue";
import { signoffLook } from "@/lib/annotations/groups";
import type { SignoffStatus } from "@/lib/annotations/types";

/** A group's sign-off as a pill: icon (shape) + label + tint, never colour alone. */
const props = defineProps<{ status: SignoffStatus; compact?: boolean }>();
const { t } = useI18n();
const ICONS: Record<SignoffStatus, Component> = { none: Shield, signed: ShieldCheck, changed: ShieldAlert };
const icon = computed(() => ICONS[props.status]);
</script>

<template>
    <span class="inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap" :class="signoffLook(status).pill" :data-signoff-state="status">
        <component :is="icon" class="size-3" aria-hidden="true" />
        <span :class="compact && 'sr-only'">{{ t(`annotations.groups.signoff.status.${status}`) }}</span>
    </span>
</template>
