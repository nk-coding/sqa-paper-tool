/**
 * Shapes of the notification routes (ADR 6, docs/develop/notifications.md): the in-app inbox below
 * `/api/me/notifications` and a member's watch level at `/api/projects/{id}/notify-level`.
 */
export const NOTIFY_LEVELS = ["all", "participating", "mentions", "off"] as const;
export type NotifyLevel = (typeof NOTIFY_LEVELS)[number];

export type NotificationKind =
    | "comment.thread" | "comment.reply" | "comment.mention" | "comment.resolved" | "comment.reopened"
    | "suggestion.created" | "suggestion.accepted" | "suggestion.rejected"
    | "claim.created" | "claim.reviewed" | "group.signed_off" | "group.revoked" | "project.auto_archive_soon"
    | "quotes.found";

export type TargetType = "thread" | "suggestion" | "claim" | "group" | "project" | "paper";

export interface AppNotification {
    id: string;
    kind: NotificationKind;
    reason: "mention" | "participant" | "watching" | "owner";
    read_at: string | null;
    created_at: string;
    project: { id: string; title: string };
    /** `via`: `token` = an agent token or the project chat acting for the person. */
    actor: { label: string; via: "user" | "token" | "guest" | "system" };
    target: { type: TargetType; id: string };
    file_id: string | null;
    file_path: string | null;
    snippet: string | null;
    detail: Record<string, unknown>;
}

export interface Inbox {
    items: AppNotification[];
    unread: number;
}

/** External delivery (ADR 6 §5, `/api/me/notify-channels`): one block per channel in the account settings. */
export const CHANNELS = ["mail", "rocketchat"] as const;
export type Channel = (typeof CHANNELS)[number];
export const CADENCES = ["soon", "hourly", "daily", "off"] as const;
export type Cadence = (typeof CADENCES)[number];

export interface NotifyChannel {
    channel: Channel;
    /** Switched on by the operator and able to send on this server. */
    available: boolean;
    address: string;
    /** mail: typed by the person instead of following the directory e-mail. */
    own_address: boolean;
    /** The directory e-mail (mail) or the sign-in username (Rocket.Chat). */
    suggested_address: string;
    verified: boolean;
    /** A confirmation link or code is out and still valid. */
    waiting: boolean;
    cadence: Cadence;
    daily_hour: number;
    timezone: string;
    language: "de" | "en";
    paused: boolean;
    pause_reason: string | null;
}

export interface ChannelChanges {
    address?: string;
    cadence?: Cadence;
    daily_hour?: number;
    timezone?: string;
    language?: "de" | "en";
}
