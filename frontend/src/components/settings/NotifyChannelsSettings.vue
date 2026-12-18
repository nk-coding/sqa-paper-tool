<script setup lang="ts">
/**
 * Global settings → Notifications (ADR 6 §5): where notifications go besides the in-app bell, one block
 * per channel (NotifyChannelBlock). The confirmation link of a typed mail address opens this section
 * with `?confirm=<token>`; it is confirmed here, while signed in, and the token leaves the URL.
 */
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { errorText } from "@/lib/api";
import { notificationsApi } from "@/lib/notifications/api";
import type { NotifyChannel } from "@/lib/notifications/types";
import NotifyChannelBlock from "./NotifyChannelBlock.vue";

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const channels = ref<NotifyChannel[]>([]);
const message = ref("");
const error = ref("");

function replace(next: NotifyChannel) {
    channels.value = channels.value.map((c) => (c.channel === next.channel ? next : c));
}

async function confirmFromLink(token: string) {
    const { confirm: _drop, ...query } = route.query;
    void router.replace({ query });
    try {
        replace(await notificationsApi.confirmMail(token));
        message.value = t("notifications.channels.mail.confirmed");
    } catch (err) {
        error.value = errorText(err);
    }
}

onMounted(async () => {
    try {
        channels.value = (await notificationsApi.channels()).channels;
    } catch (err) {
        error.value = errorText(err);
        return;
    }
    const token = route.query.confirm;
    if (typeof token === "string" && token) await confirmFromLink(token);
});
</script>

<template>
    <section class="space-y-4" data-testid="notify-channels-settings">
        <div>
            <h2 class="text-sm font-semibold">{{ t("notifications.channels.title") }}</h2>
            <p class="text-xs text-muted-foreground">{{ t("notifications.channels.hint") }}</p>
        </div>
        <p v-if="message" class="text-xs text-muted-foreground" data-testid="channels-message">{{ message }}</p>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        <NotifyChannelBlock v-for="c in channels" :key="c.channel" :channel="c" class="border-t border-border pt-3" @saved="replace" />
    </section>
</template>
