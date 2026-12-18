<script setup lang="ts">
/**
 * One delivery channel in the account's Notifications section (ADR 6 §5): its address (prefilled,
 * editable; a typed address is confirmed by a link, a Rocket.Chat username by a code the bot sends),
 * its status and its cadence (soon / hourly / daily at an hour / off). Every save sends the browser's
 * time zone and the UI language, which the messages use.
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import Segmented from "@/components/editor/shell/Segmented.vue";
import { errorText } from "@/lib/api";
import { notificationsApi } from "@/lib/notifications/api";
import { CADENCES, type Cadence, type ChannelChanges, type NotifyChannel } from "@/lib/notifications/types";

const props = defineProps<{ channel: NotifyChannel }>();
const emit = defineEmits<{ saved: [channel: NotifyChannel] }>();
const { t, locale } = useI18n();

const address = ref(props.channel.address);
const code = ref("");
const busy = ref(false);
const message = ref("");
const error = ref("");
watch(() => props.channel.address, (a) => (address.value = a));

const id = computed(() => `notify-${props.channel.channel}`);
const label = (key: string) => t(`notifications.channels.${props.channel.channel}.${key}`);
const status = computed(() => {
    const c = props.channel;
    if (!c.available) return "unavailable";
    if (c.paused) return "paused";
    if (c.verified) return "verified";
    if (c.waiting) return "waiting";
    return c.address ? "unverified" : "none";
});
const cadences = computed(() => CADENCES.map((value) => ({ value, label: t(`notifications.channels.cadence.${value}`) })));
const hours = Array.from({ length: 24 }, (_, h) => h);
const hourLabel = (h: number) => `${String(h).padStart(2, "0")}:00`;

async function run(fn: () => Promise<NotifyChannel | null>, done = "") {
    busy.value = true;
    error.value = message.value = "";
    try {
        const next = await fn();
        if (next) emit("saved", next);
        message.value = done;
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}

function save(changes: ChannelChanges, done = "") {
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || undefined;
    const language = locale.value === "en" ? "en" : "de";
    return run(() => notificationsApi.saveChannel(props.channel.channel, { ...changes, timezone, language }), done);
}

const saveAddress = () => save({ address: address.value.trim() }, label("addressSaved"));
const setCadence = (cadence: Cadence) => save({ cadence });
const setHour = (hour: unknown) => save({ daily_hour: Number(hour) });
const resend = () => run(async () => (await notificationsApi.resendConfirmation(props.channel.channel), null), label("sent"));
const verify = () =>
    run(async () => {
        const next = await notificationsApi.verifyRocketChat(code.value.trim());
        code.value = "";
        return next;
    });
</script>

<template>
    <section class="space-y-2" :data-channel="channel.channel">
        <div class="flex items-center gap-2">
            <h3 class="text-sm font-medium">{{ label("title") }}</h3>
            <span class="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground" data-testid="channel-status" :data-status="status">
                {{ t(`notifications.channels.status.${status}`) }}
            </span>
        </div>
        <p class="text-xs text-muted-foreground">{{ label("hint") }}</p>
        <p v-if="channel.paused && channel.pause_reason" class="text-xs text-destructive">
            {{ t("notifications.channels.pausedBecause", { reason: channel.pause_reason }) }}
        </p>
        <form class="flex flex-wrap items-end gap-2" @submit.prevent="saveAddress">
            <div class="space-y-1">
                <Label :for="id" class="text-xs">{{ label("address") }}</Label>
                <Input :id="id" v-model="address" :placeholder="channel.suggested_address" class="h-8 w-72 text-xs" :disabled="busy" />
            </div>
            <Button type="submit" size="sm" variant="outline" :disabled="busy || address.trim() === channel.address">{{ t("notifications.channels.save") }}</Button>
            <Button v-if="channel.available && channel.address && !channel.verified" type="button" size="sm" variant="ghost" :disabled="busy" data-testid="channel-resend" @click="resend">
                {{ label("resend") }}
            </Button>
        </form>
        <form v-if="channel.channel === 'rocketchat' && channel.waiting" class="flex items-end gap-2" @submit.prevent="verify">
            <div class="space-y-1">
                <Label :for="`${id}-code`" class="text-xs">{{ t("notifications.channels.rocketchat.code") }}</Label>
                <Input :id="`${id}-code`" v-model="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" class="h-8 w-28 font-mono text-xs" />
            </div>
            <Button type="submit" size="sm" :disabled="busy || code.trim().length !== 6">{{ t("notifications.channels.rocketchat.verify") }}</Button>
        </form>
        <div class="flex flex-wrap items-center gap-3 pt-1">
            <span class="text-xs text-muted-foreground">{{ t("notifications.channels.cadence.label") }}</span>
            <Segmented :model-value="channel.cadence" :options="cadences" :label="t('notifications.channels.cadence.label')" @update:model-value="setCadence" />
            <Select v-if="channel.cadence === 'daily'" :model-value="String(channel.daily_hour)" @update:model-value="setHour">
                <SelectTrigger size="sm" class="h-7 w-24 text-xs" :aria-label="t('notifications.channels.cadence.hour')"><SelectValue /></SelectTrigger>
                <SelectContent>
                    <SelectItem v-for="h in hours" :key="h" :value="String(h)" class="text-xs">{{ hourLabel(h) }}</SelectItem>
                </SelectContent>
            </Select>
        </div>
        <p v-if="message" class="text-xs text-muted-foreground">{{ message }}</p>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
    </section>
</template>
