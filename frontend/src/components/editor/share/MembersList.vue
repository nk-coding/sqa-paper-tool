<script setup lang="ts">
/**
 * Members of the project with their roles (Share & members panel). The owner adds people
 * (MemberAdd), changes roles and removes members; everybody else sees the list read-only.
 */
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errorText } from "@/lib/api";
import type { Member, ProjectRole } from "@/lib/writing/types";
import { useSession } from "../shell/inject";
import MemberAdd from "./MemberAdd.vue";

const { t } = useI18n();
const session = useSession();
const { ctx } = session;
const members = ref<Member[]>([]);
const error = ref<string | null>(null);
const isOwner = computed(() => ctx.role.value === "owner" && !ctx.shareToken);
const ROLES: ProjectRole[] = ["editor", "commenter", "viewer"];

async function load() {
    error.value = null;
    try {
        members.value = await session.api.members();
    } catch (err) {
        error.value = errorText(err);
    }
}

async function run(action: () => Promise<unknown>) {
    error.value = null;
    try {
        await action();
        await load();
    } catch (err) {
        error.value = errorText(err);
    }
}

function setRole(m: Member, role: unknown) {
    if (typeof role === "string" && role !== m.role) void run(() => session.api.setMember(m.user_id, role as ProjectRole));
}

let off: (() => void) | null = null;
onMounted(() => {
    void load();
    off = ctx.onEvent("members", () => void load());
});
onBeforeUnmount(() => off?.());
</script>

<template>
    <section class="space-y-2">
        <h3 class="text-xs font-semibold">{{ t("editor.members.title") }}</h3>
        <p class="text-[11px] text-muted-foreground">{{ isOwner ? t("editor.members.introOwner") : t("editor.members.intro") }}</p>
        <MemberAdd v-if="isOwner" @added="load" />
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        <ul class="divide-y divide-border">
            <li v-for="m in members" :key="m.user_id" class="flex min-h-9 items-center gap-2 py-1 text-xs">
                <span class="min-w-0 flex-1 truncate">
                    {{ m.display_name }} <span v-if="m.username" class="text-muted-foreground">@{{ m.username }}</span>
                </span>
                <template v-if="isOwner && m.role !== 'owner'">
                    <Select :model-value="m.role" @update:model-value="setRole(m, $event)">
                        <SelectTrigger size="sm" class="h-7 w-28 text-xs" :aria-label="t('editor.members.roleLabel')"><SelectValue /></SelectTrigger>
                        <SelectContent>
                            <SelectItem v-for="r in ROLES" :key="r" :value="r" class="text-xs">{{ t(`editor.role.${r}`) }}</SelectItem>
                        </SelectContent>
                    </Select>
                    <TooltipButton variant="ghost" size="icon-sm" align="end" :tooltip="t('editor.members.remove')" @click="run(() => session.api.removeMember(m.user_id))">
                        <X class="size-3.5" />
                    </TooltipButton>
                </template>
                <span v-else class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{{ t(`editor.role.${m.role}`) }}</span>
            </li>
        </ul>
    </section>
</template>
