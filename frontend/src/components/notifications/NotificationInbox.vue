<script setup lang="ts">
/**
 * The inbox in the bell's popover (ADR 6 §4): a header band with *Unread* / *All* and *Mark all as
 * read*, then one row per notification (who did what, the project and file, the snippet, how long ago;
 * unread rows in a stronger weight). A row opens its target and marks it read. Rows follow the list
 * keyboard (lib/rowList.ts).
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { CheckCheck } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import Segmented from "@/components/editor/shell/Segmented.vue";
import { formatShortDate } from "@/lib/format";
import { line, relativeTime, targetLink } from "@/lib/notifications/display";
import type { AppNotification } from "@/lib/notifications/types";
import { useRowListKeys } from "@/lib/rowList";
import { useNotificationsStore } from "@/stores/notifications";

const emit = defineEmits<{ opened: [] }>();
const { t, locale } = useI18n();
const router = useRouter();
const store = useNotificationsStore();
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

const filter = computed({
    get: () => (store.unreadOnly ? "unread" : "all"),
    set: (v: "unread" | "all") => {
        store.unreadOnly = v === "unread";
        void store.load();
    },
});
const options = computed(() => [
    { value: "unread" as const, label: t("notifications.unread") },
    { value: "all" as const, label: t("notifications.all") },
]);
const text = (n: AppNotification) => line(n, t, (iso) => formatShortDate(iso, locale.value));

async function open(n: AppNotification) {
    emit("opened");
    await router.push(targetLink(n));
    await store.markRead(n);
}
</script>

<template>
    <section :aria-label="t('notifications.title')" data-testid="notifications-inbox">
        <header class="flex h-10 items-center gap-2 bg-panel-header px-3">
            <h2 class="text-sm font-semibold">{{ t("notifications.title") }}</h2>
            <Segmented v-model="filter" :options="options" :label="t('notifications.filter')" class="ml-auto" />
            <TooltipButton variant="ghost" size="icon-sm" :tooltip="t('notifications.markAll')" :disabled="!store.unread" data-testid="notifications-mark-all" @click="store.markAllRead()">
                <CheckCheck />
            </TooltipButton>
        </header>
        <p v-if="store.error" class="px-3 py-4 text-xs text-destructive">{{ t("notifications.error") }}</p>
        <p v-else-if="!store.shown.length" class="px-3 py-6 text-center text-xs text-muted-foreground">
            {{ store.unreadOnly ? t("notifications.noneUnread") : t("notifications.none") }}
        </p>
        <ul v-else ref="list" class="max-h-[60vh] divide-y overflow-auto">
            <li v-for="n in store.shown" :key="n.id">
                <button
                    type="button"
                    data-row
                    class="row-focus flex w-full flex-col gap-0.5 px-3 py-2 text-left text-xs hover:bg-accent/60"
                    :class="n.read_at ? 'text-muted-foreground' : 'text-foreground'"
                    :data-notification="n.id"
                    :data-unread="!n.read_at || undefined"
                    @click="open(n)"
                >
                    <span class="flex items-baseline gap-2">
                        <span class="min-w-0 flex-1" :class="!n.read_at && 'font-semibold'">{{ text(n) }}</span>
                        <span class="shrink-0 text-[11px] text-muted-foreground tabular-nums">{{ relativeTime(n.created_at, locale) }}</span>
                    </span>
                    <span class="truncate text-[11px] text-muted-foreground">
                        {{ n.project.title }}<template v-if="n.file_path"> · {{ n.file_path }}</template>
                    </span>
                    <span v-if="n.snippet" class="line-clamp-2 text-muted-foreground">{{ n.snippet }}</span>
                </button>
            </li>
        </ul>
    </section>
</template>
