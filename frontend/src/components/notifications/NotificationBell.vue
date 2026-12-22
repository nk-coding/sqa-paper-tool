<script setup lang="ts">
/**
 * The bell at the foot of both rails, above the settings gear (ADR 6 §4): an icon only, its name and
 * the unread count as the tooltip, a small dot while anything is unread. It opens the inbox as a
 * popover beside the rail. Not for share-link guests (they never receive anything).
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Bell } from "@lucide/vue";
import { TooltipButton } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { RAIL_BUTTON, RAIL_FOCUS } from "@/components/layout/nav";
import { useNotificationsStore } from "@/stores/notifications";
import NotificationInbox from "./NotificationInbox.vue";

const { t } = useI18n();
const store = useNotificationsStore();
store.watch();
const open = ref(false);
watch(open, (v) => v && void store.load());

const tooltip = computed(() =>
    store.unread ? t("notifications.bellUnread", { n: store.unread }) : t("notifications.title"),
);
</script>

<template>
    <Popover v-model:open="open">
        <PopoverTrigger as-child>
            <TooltipButton
                variant="ghost"
                size="icon"
                side="right"
                :tooltip="tooltip"
                data-rail="notifications"
                :class="[RAIL_BUTTON, RAIL_FOCUS, 'relative', open ? 'bg-sidebar-accent text-foreground' : 'text-muted-foreground hover:bg-sidebar-accent/60']"
            >
                <Bell class="size-5" :stroke-width="open ? 2 : 1.75" />
                <span v-if="store.unread" class="absolute top-2 right-2 size-2 rounded-full bg-primary ring-2 ring-desk" data-testid="notifications-dot" />
            </TooltipButton>
        </PopoverTrigger>
        <PopoverContent side="right" align="end" :side-offset="8" class="w-96 p-0">
            <NotificationInbox @opened="open = false" />
        </PopoverContent>
    </Popover>
</template>
