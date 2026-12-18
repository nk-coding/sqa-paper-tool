/** Client of the inbox (`/api/me/notifications`, session only) and of a member's watch level. */
import { request } from "@/lib/api";
import type { Inbox, NotifyLevel } from "./types";

const enc = encodeURIComponent;

export const notificationsApi = {
    list: (unread = false) => request<Inbox>("/me/notifications", { query: { unread: unread || undefined, limit: 50 } }),
    markRead: (ids: string[]) => request<{ unread: number }>("/me/notifications/read", { method: "POST", body: { ids } }),
    markAllRead: () => request<{ unread: number }>("/me/notifications/read", { method: "POST", body: { all: true } }),
    level: (projectId: string) => request<{ level: NotifyLevel }>(`/projects/${enc(projectId)}/notify-level`),
    setLevel: (projectId: string, level: NotifyLevel) =>
        request<{ level: NotifyLevel }>(`/projects/${enc(projectId)}/notify-level`, { method: "PUT", body: { level } }),
};
