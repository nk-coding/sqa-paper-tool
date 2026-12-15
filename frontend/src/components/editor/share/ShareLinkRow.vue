<script setup lang="ts">
/** One share link: role pill, label, creator, dates; renew (when the caller may) and revoke, which asks
 *  once more before it acts. An expired link can still be renewed. */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { formatShortDate } from "@/lib/format";
import { SHARE_LINK_DAYS, type ShareLink } from "@/lib/writing/types";

const props = defineProps<{ link: ShareLink }>();
const emit = defineEmits<{ revoke: []; renew: [] }>();
const { t, locale } = useI18n();
const confirming = ref(false);

const creator = computed(() =>
    props.link.created_by_name ? t("editor.share.createdBy", { name: props.link.created_by_name }) : t("editor.share.creatorGone"),
);

const state = computed(() => {
    if (props.link.revoked_at) return "revoked";
    if (props.link.expires_at && new Date(props.link.expires_at) < new Date()) return "expired";
    return "active";
});

function revoke() {
    if (!confirming.value) {
        confirming.value = true;
        window.setTimeout(() => (confirming.value = false), 3000);
        return;
    }
    emit("revoke");
}
</script>

<template>
    <li class="flex items-center gap-2 py-1.5 text-xs" :class="state === 'active' ? '' : 'opacity-60'">
        <span
            class="rounded-full px-2 py-0.5 text-[11px]"
            :class="link.role === 'editor' ? 'bg-accent-blue/15 text-accent-blue' : 'bg-muted text-muted-foreground'"
        >{{ t(`editor.share.role.${link.role}`) }}</span>
        <div class="min-w-0 flex-1">
            <p class="truncate">{{ link.label || t("editor.share.unlabelled") }} <span v-if="link.prefix" class="font-mono text-muted-foreground">{{ link.prefix }}…</span></p>
            <p class="truncate text-[11px] text-muted-foreground">
                {{ t("editor.share.createdAt", { date: formatShortDate(link.created_at, locale) }) }} {{ creator }}
                <template v-if="link.last_used_at"> · {{ t("editor.share.usedAt", { date: formatShortDate(link.last_used_at, locale) }) }}</template>
                <template v-if="link.expires_at && state === 'active'"> · {{ t("editor.share.expiresAt", { date: formatShortDate(link.expires_at, locale) }) }}</template>
            </p>
        </div>
        <span v-if="state !== 'active'" class="text-[11px] text-muted-foreground">{{ t(`editor.share.state.${state}`) }}</span>
        <Tooltip v-if="link.renewable && state !== 'revoked'">
            <TooltipTrigger as-child>
                <Button variant="ghost" size="xs" @click="emit('renew')">{{ t("editor.share.renew") }}</Button>
            </TooltipTrigger>
            <TooltipContent>{{ t("editor.share.renewHint", { days: SHARE_LINK_DAYS }) }}</TooltipContent>
        </Tooltip>
        <Button v-if="state === 'active'" variant="ghost" size="xs" :class="confirming ? 'text-destructive' : ''" @click="revoke">
            {{ confirming ? t("editor.share.revokeConfirm") : t("editor.share.revoke") }}
        </Button>
    </li>
</template>
