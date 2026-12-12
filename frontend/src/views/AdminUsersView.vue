<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Plus } from "@lucide/vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import AppHeader from "@/components/layout/AppHeader.vue";
import PageShell from "@/components/layout/PageShell.vue";
import { api, errorText } from "@/lib/api";
import type { Role, User } from "@/types";

const { t } = useI18n();
const users = ref<User[]>([]);
const error = ref<string | null>(null);
const form = ref({ username: "", display_name: "", password: "", role: "member" as Role });

async function load() {
    try {
        users.value = await api.users.list();
    } catch (err) {
        error.value = errorText(err);
    }
}
async function create() {
    error.value = null;
    try {
        await api.users.create({ ...form.value, username: form.value.username.trim() });
        form.value = { username: "", display_name: "", password: "", role: "member" };
        await load();
    } catch (err) {
        error.value = errorText(err);
    }
}
async function update(u: User, patch: Partial<Pick<User, "role" | "disabled">>) {
    try {
        await api.users.update(u.id, patch);
        await load();
    } catch (err) {
        error.value = errorText(err);
    }
}
onMounted(load);
</script>

<template>
    <PageShell>
        <template #header><AppHeader /></template>
        <form class="flex flex-wrap items-end gap-2 border-b px-3 py-2" @submit.prevent="create">
            <Input v-model="form.username" :placeholder="t('settings.admin.username')" class="h-8 w-40 text-xs" />
            <Input v-model="form.display_name" :placeholder="t('settings.admin.displayName')" class="h-8 w-48 text-xs" />
            <Input v-model="form.password" type="password" :placeholder="t('settings.admin.password')" class="h-8 w-40 text-xs" />
            <select v-model="form.role" class="h-8 rounded-md border border-input bg-background px-2 text-xs">
                <option value="member">{{ t("shell.role.member") }}</option>
                <option value="admin">{{ t("shell.role.admin") }}</option>
            </select>
            <Button type="submit" size="sm" :disabled="!form.username.trim() || form.password.length < 8"><Plus />{{ t("settings.admin.create") }}</Button>
        </form>
        <p v-if="error" class="px-3 py-2 text-xs text-destructive">{{ error }}</p>
        <div class="min-h-0 flex-1 overflow-auto">
            <ul class="divide-y">
                <li v-for="u in users" :key="u.id" class="flex items-center gap-3 px-3 py-2">
                    <div class="min-w-0 flex-1">
                        <p class="text-sm font-medium" :class="u.disabled && 'text-muted-foreground line-through'">{{ u.display_name || u.username }}</p>
                        <p class="font-mono text-xs text-muted-foreground">{{ u.username }}</p>
                    </div>
                    <Badge variant="secondary">{{ t(`shell.role.${u.role}`) }}</Badge>
                    <select :value="u.role" class="h-7 rounded-md border border-input bg-background px-2 text-xs" @change="update(u, { role: ($event.target as HTMLSelectElement).value as Role })">
                        <option value="member">{{ t("shell.role.member") }}</option>
                        <option value="admin">{{ t("shell.role.admin") }}</option>
                    </select>
                    <Button variant="outline" size="sm" @click="update(u, { disabled: !u.disabled })">
                        {{ u.disabled ? t("settings.admin.enable") : t("settings.admin.disable") }}
                    </Button>
                </li>
            </ul>
        </div>
    </PageShell>
</template>
