<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { Role } from "@/types";

/** The member-or-admin choice of an account (admin page: a new user and every listed one). */
defineProps<{ modelValue: Role; triggerClass?: string }>();
const emit = defineEmits<{ "update:modelValue": [role: Role] }>();
const { t } = useI18n();
const ROLES: Role[] = ["member", "admin"];
</script>

<template>
    <Select :model-value="modelValue" @update:model-value="emit('update:modelValue', $event as Role)">
        <SelectTrigger size="sm" :class="['text-xs', triggerClass]" :aria-label="t('settings.admin.role')"><SelectValue /></SelectTrigger>
        <SelectContent>
            <SelectItem v-for="r in ROLES" :key="r" :value="r" class="text-xs">{{ t(`shell.role.${r}`) }}</SelectItem>
        </SelectContent>
    </Select>
</template>
