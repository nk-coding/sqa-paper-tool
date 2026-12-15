<script setup lang="ts">
/**
 * Members of the project with their roles (Share & members panel). The owner invites people
 * (MemberAdd), sees and withdraws pending invitations, changes roles and removes members;
 * everybody else sees the member list read-only (ADR 3 §11).
 */
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Undo2, X } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errorText } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import type { Member, ProjectInvitation, ProjectRole } from "@/lib/writing/types";
import { useSession } from "../shell/inject";
import MemberAdd from "./MemberAdd.vue";

const { t, locale } = useI18n();
const session = useSession();
const { ctx } = session;
const members = ref<Member[]>([]);
const pending = ref<ProjectInvitation[]>([]);
const error = ref<string | null>(null);
const isOwner = computed(() => ctx.role.value === "owner" && !ctx.shareToken);
const ROLES: ProjectRole[] = ["editor", "commenter", "viewer"];

async function load() {
    error.value = null;
    try {
        const [list, invited] = await Promise.all([session.api.members(), isOwner.value ? session.api.invitations() : []]);
        members.value = list;
        pending.value = invited;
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
                        <SelectTrigger size="xs" class="w-28 text-xs" :aria-label="t('editor.members.roleLabel')"><SelectValue /></SelectTrigger>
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
        <template v-if="isOwner && pending.length">
            <h4 class="pt-1 text-[11px] font-medium text-muted-foreground">{{ t("editor.members.pending") }}</h4>
            <ul class="divide-y divide-border" data-testid="pending-invitations">
                <li v-for="i in pending" :key="i.id" class="flex min-h-9 items-center gap-2 py-1 text-xs">
                    <span class="min-w-0 flex-1 truncate">
                        {{ i.display_name }} <span class="text-muted-foreground">@{{ i.username }}</span>
                        <span class="block truncate text-[11px] text-muted-foreground">{{ t("editor.members.invitedBy", { name: i.invited_by, date: formatShortDate(i.created_at, locale) }) }}</span>
                    </span>
                    <span class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{{ t("editor.members.invited") }} · {{ t(`editor.role.${i.role}`) }}</span>
                    <TooltipButton variant="ghost" size="icon-sm" align="end" :tooltip="t('editor.members.withdraw')" @click="run(() => session.api.withdrawInvitation(i.id))">
                        <Undo2 class="size-3.5" />
                    </TooltipButton>
                </li>
            </ul>
        </template>
    </section>
</template>
