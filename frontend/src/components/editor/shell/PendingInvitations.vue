<script setup lang="ts">
/**
 * Projects page: the caller's pending invitations (ADR 3 §11) as rows above the project list, each
 * with accept and decline. A project joins the list only once accepted; nothing shows without
 * invitations.
 */
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, Mail, X } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import { errorText } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import { projectsApi } from "@/lib/writing/api";
import type { MyInvitation } from "@/lib/writing/types";

const emit = defineEmits<{ joined: [projectId: string] }>();
const { t, locale } = useI18n();
const invitations = ref<MyInvitation[]>([]);
const error = ref<string | null>(null);

async function load() {
    try {
        invitations.value = await projectsApi.invitations();
    } catch (err) {
        error.value = errorText(err);
    }
}

async function answer(inv: MyInvitation, accept: boolean) {
    error.value = null;
    try {
        if (accept) await projectsApi.acceptInvitation(inv.id);
        else await projectsApi.declineInvitation(inv.id);
        invitations.value = invitations.value.filter((i) => i.id !== inv.id);
        if (accept) emit("joined", inv.project.id);
    } catch (err) {
        error.value = errorText(err);
        await load();
    }
}

onMounted(load);
</script>

<template>
    <section v-if="invitations.length || error" class="border-b" data-testid="pending-invitations">
        <h2 class="px-3 pt-3 pb-1 text-xs font-semibold text-muted-foreground">{{ t("editor.invitations.title") }}</h2>
        <p v-if="error" class="px-3 py-1 text-xs text-destructive">{{ error }}</p>
        <ul class="divide-y">
            <li v-for="inv in invitations" :key="inv.id" class="flex items-center gap-3 py-2 pr-2 pl-3">
                <Mail class="size-4 shrink-0 text-muted-foreground" />
                <span class="min-w-0 flex-1 truncate text-sm font-medium">{{ inv.project.title }}</span>
                <span class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{{ t(`editor.role.${inv.role}`) }}</span>
                <span class="w-36 truncate text-xs text-muted-foreground">{{ t("editor.invitations.invitedBy", { name: inv.invited_by || inv.project.owner.display_name }) }}</span>
                <span class="w-28 text-right text-xs text-muted-foreground tabular-nums">{{ formatShortDate(inv.created_at, locale) }}</span>
                <Button size="sm" class="h-7 text-xs" @click="answer(inv, true)"><Check />{{ t("editor.invitations.accept") }}</Button>
                <TooltipButton variant="ghost" size="icon-sm" align="end" :tooltip="t('editor.invitations.decline')" @click="answer(inv, false)">
                    <X class="size-3.5" />
                </TooltipButton>
            </li>
        </ul>
    </section>
</template>
