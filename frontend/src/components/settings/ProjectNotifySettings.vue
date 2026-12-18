<script setup lang="ts">
/**
 * Project settings → Notifications (ADR 6 §3): the member's own watch level in this project, one of
 * four; every member sees and changes only their own (`PUT /projects/{id}/notify-level`, refused to
 * tokens and share links). The line below says where notifications go (the app, and each confirmed
 * channel that is switched on, with its cadence) and links to the account section that changes it.
 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink, useRoute } from "vue-router";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { useProjectShell } from "@/components/layout/projectShell";
import { errorText } from "@/lib/api";
import { notificationsApi } from "@/lib/notifications/api";
import { NOTIFY_LEVELS, type NotifyChannel, type NotifyLevel } from "@/lib/notifications/types";
import { PROJECT_SETTINGS_QUERY, SETTINGS_QUERY, withDialog } from "./dialogQuery";

const { t } = useI18n();
const shell = useProjectShell()!;
const projectId = computed(() => shell.projectId.value ?? "");
const level = ref<NotifyLevel | null>(null);
const busy = ref(false);
const error = ref("");
const channels = ref<NotifyChannel[]>([]);
const route = useRoute();
const accountLink = computed(() => ({ query: withDialog(withDialog(route.query, PROJECT_SETTINGS_QUERY, null), SETTINGS_QUERY, "notifications") }));
const where = computed(() => {
    const parts = [t("notifications.project.whereApp")];
    for (const c of channels.value) {
        if (!c.available || !c.verified || c.paused || c.cadence === "off") continue;
        const cadence = t(`notifications.channels.cadence.${c.cadence}`);
        parts.push(t(`notifications.project.where_${c.channel}`, { address: c.address, cadence }));
    }
    return parts.join("; ");
});

onMounted(async () => {
    try {
        level.value = (await notificationsApi.level(projectId.value)).level;
        channels.value = (await notificationsApi.channels()).channels;
    } catch (err) {
        error.value = errorText(err);
    }
});

async function choose(value: unknown) {
    const next = value as NotifyLevel;
    if (!NOTIFY_LEVELS.includes(next) || next === level.value) return;
    const before = level.value;
    level.value = next;
    busy.value = true;
    error.value = "";
    try {
        level.value = (await notificationsApi.setLevel(projectId.value, next)).level;
    } catch (err) {
        level.value = before;
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <section class="space-y-3" data-testid="notify-level-settings">
        <div>
            <h2 class="text-sm font-semibold">{{ t("notifications.project.title") }}</h2>
            <p class="text-xs text-muted-foreground">{{ t("notifications.project.hint") }}</p>
        </div>
        <RadioGroup
            v-if="level"
            :model-value="level"
            :disabled="busy"
            class="max-w-lg gap-0 divide-y divide-border rounded-md border"
            :aria-label="t('notifications.project.title')"
            @update:model-value="choose"
        >
            <label
                v-for="l in NOTIFY_LEVELS"
                :key="l"
                class="flex cursor-pointer items-start gap-2.5 px-3 py-2 hover:bg-accent/60"
                :class="level === l && 'bg-accent/60'"
                :data-level="l"
            >
                <RadioGroupItem :value="l" class="mt-0.5" />
                <span class="min-w-0 flex-1">
                    <span class="block text-sm font-medium">{{ t(`notifications.project.levels.${l}`) }}</span>
                    <span class="block text-xs text-muted-foreground">{{ t(`notifications.project.levels.${l}Hint`) }}</span>
                </span>
            </label>
        </RadioGroup>
        <p class="text-xs text-muted-foreground" data-testid="notify-where">
            {{ t("notifications.project.where", { where }) }}
            <RouterLink :to="accountLink" class="underline underline-offset-2 hover:text-foreground">{{ t("notifications.project.change") }}</RouterLink>
        </p>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
    </section>
</template>
