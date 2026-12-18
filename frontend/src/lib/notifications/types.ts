/**
 * Shapes of the notification routes (ADR 6, docs/develop/notifications.md): the in-app inbox below
 * `/api/me/notifications` and a member's watch level at `/api/projects/{id}/notify-level`.
 */
export const NOTIFY_LEVELS = ["all", "participating", "mentions", "off"] as const;
export type NotifyLevel = (typeof NOTIFY_LEVELS)[number];

export type NotificationKind =
    | "comment.thread" | "comment.reply" | "comment.mention" | "comment.resolved" | "comment.reopened"
    | "suggestion.created" | "suggestion.accepted" | "suggestion.rejected"
    | "claim.created" | "claim.reviewed" | "group.signed_off" | "group.revoked" | "project.auto_archive_soon";

export type TargetType = "thread" | "suggestion" | "claim" | "group" | "project";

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
