<script setup lang="ts">
/** One share link: role pill, label, dates; revoke asks once more before it acts. */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { formatShortDate } from "@/lib/format";
import type { ShareLink } from "@/lib/writing/types";

const props = defineProps<{ link: ShareLink }>();
const emit = defineEmits<{ revoke: [] }>();
const { t, locale } = useI18n();
const confirming = ref(false);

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
                {{ t("editor.share.createdAt", { date: formatShortDate(link.created_at, locale) }) }}
                <template v-if="link.last_used_at"> · {{ t("editor.share.usedAt", { date: formatShortDate(link.last_used_at, locale) }) }}</template>
                <template v-if="link.expires_at && state === 'active'"> · {{ t("editor.share.expiresAt", { date: formatShortDate(link.expires_at, locale) }) }}</template>
            </p>
        </div>
        <span v-if="state !== 'active'" class="text-[11px] text-muted-foreground">{{ t(`editor.share.state.${state}`) }}</span>
        <Button v-else variant="ghost" size="xs" :class="confirming ? 'text-destructive' : ''" @click="revoke">
            {{ confirming ? t("editor.share.revokeConfirm") : t("editor.share.revoke") }}
        </Button>
    </li>
</template>
