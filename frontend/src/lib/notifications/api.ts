/**
 * Client of the inbox (`/api/me/notifications`), the delivery channels (`/api/me/notify-channels`),
 * both session only, and of a member's watch level.
 */
import { request } from "@/lib/api";
import type { Channel, ChannelChanges, Inbox, NotifyChannel, NotifyLevel } from "./types";

const enc = encodeURIComponent;

export const notificationsApi = {
    list: (unread = false) => request<Inbox>("/me/notifications", { query: { unread: unread || undefined, limit: 50 } }),
    markRead: (ids: string[]) => request<{ unread: number }>("/me/notifications/read", { method: "POST", body: { ids } }),
    markAllRead: () => request<{ unread: number }>("/me/notifications/read", { method: "POST", body: { all: true } }),
    level: (projectId: string) => request<{ level: NotifyLevel }>(`/projects/${enc(projectId)}/notify-level`),
    setLevel: (projectId: string, level: NotifyLevel) =>
        request<{ level: NotifyLevel }>(`/projects/${enc(projectId)}/notify-level`, { method: "PUT", body: { level } }),
    channels: () => request<{ channels: NotifyChannel[] }>("/me/notify-channels"),
    saveChannel: (channel: Channel, changes: ChannelChanges) =>
        request<NotifyChannel>(`/me/notify-channels/${channel}`, { method: "PUT", body: changes }),
    resendConfirmation: (channel: Channel) =>
        request<{ queued: boolean }>(`/me/notify-channels/${channel}/confirmation`, { method: "POST" }),
    confirmMail: (secret: string) =>
        request<NotifyChannel>("/me/notify-channels/mail/confirm", { method: "POST", body: { secret } }),
    verifyRocketChat: (secret: string) =>
        request<NotifyChannel>("/me/notify-channels/rocketchat/verify", { method: "POST", body: { secret } }),
};
