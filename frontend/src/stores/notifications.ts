/**
 * The signed-in person's in-app inbox (ADR 6 §4): the newest notifications and the unread count for
 * the bell in both rails. Fresh when the popover opens, when the window regains focus and every 60 s
 * while the page is visible (`watch()`, started by the bell; no stream of its own). Opening a row marks
 * it read; "Mark all as read" marks everything.
 */
import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { useDocumentVisibility, useEventListener, useIntervalFn } from "@vueuse/core";
import { notificationsApi } from "@/lib/notifications/api";
import type { AppNotification } from "@/lib/notifications/types";

export const POLL_MS = 60_000;

export const useNotificationsStore = defineStore("notifications", () => {
    const items = ref<AppNotification[]>([]);
    const unread = ref(0);
    const unreadOnly = ref(false);
    const loading = ref(false);
    const error = ref(false);
    const shown = computed(() => (unreadOnly.value ? items.value.filter((n) => !n.read_at) : items.value));

    async function load(): Promise<void> {
        loading.value = true;
        try {
            const box = await notificationsApi.list(unreadOnly.value);
            items.value = box.items;
            unread.value = box.unread;
            error.value = false;
        } catch {
            error.value = true;
        } finally {
            loading.value = false;
        }
    }

    function setRead(ids: Set<string> | null): void {
        const now = new Date().toISOString();
        items.value = items.value.map((n) => (!n.read_at && (!ids || ids.has(n.id)) ? { ...n, read_at: now } : n));
    }

    async function markRead(n: AppNotification): Promise<void> {
        if (n.read_at) return;
        setRead(new Set([n.id]));
        unread.value = (await notificationsApi.markRead([n.id])).unread;
    }

    async function markAllRead(): Promise<void> {
        setRead(null);
        unread.value = (await notificationsApi.markAllRead()).unread;
    }

    /** Keep the count fresh while a bell is mounted (call in its setup; stops with it). */
    function watch(): void {
        const visible = useDocumentVisibility();
        void load();
        useIntervalFn(() => visible.value === "visible" && void load(), POLL_MS);
        useEventListener(window, "focus", () => void load());
    }

    return { items, unread, unreadOnly, loading, error, shown, load, markRead, markAllRead, watch };
});
