<script setup lang="ts">
/**
 * The notification bell in the mobile top bar (ADR 6 §4, ADR 7 §1): the rail's bell as a 44 px
 * target, its inbox in a sheet instead of a popover. A row opens its target (a thread opens its sheet
 * over the PDF tab) and closes the inbox.
 */
import { TooltipHint } from "@/components/ui/tooltip";
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Bell } from "@lucide/vue";
import NotificationInbox from "@/components/notifications/NotificationInbox.vue";
import { Sheet } from "@/components/ui/sheet";
import { useNotificationsStore } from "@/stores/notifications";

const { t } = useI18n();
const store = useNotificationsStore();
store.watch();
const open = ref(false);
watch(open, (v) => v && void store.load());
const label = computed(() => (store.unread ? t("notifications.bellUnread", { n: store.unread }) : t("notifications.title")));
</script>

<template>
    <TooltipHint :text="label" side="bottom">
        <button
            type="button"
            class="relative flex size-11 shrink-0 items-center justify-center rounded-md text-foreground/80 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            :aria-label="label"
            aria-haspopup="dialog"
            data-mobile-bell
            @click="open = true"
        >
            <Bell class="size-5" />
            <span v-if="store.unread" class="absolute top-2.5 right-2.5 size-2 rounded-full bg-primary ring-2 ring-desk" data-testid="notifications-dot" />
        </button>
    </TooltipHint>
    <Sheet v-model:open="open" :title="t('notifications.title')">
        <NotificationInbox @opened="open = false" />
    </Sheet>
</template>
