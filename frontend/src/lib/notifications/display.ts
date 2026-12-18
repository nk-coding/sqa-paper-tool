/**
 * How an inbox row reads and where it leads (ADR 6 §4): the line ("Anna (via agent) replied"), the
 * i18n key per kind (a mention reads as one whatever the kind) and the deep link into the project
 * (`?thread=`, `?suggestion=`, `?claim=` on the manuscript, `?group=` on Verify; the archiving notice
 * opens the project settings).
 */
import type { RouteLocationRaw } from "vue-router";
import type { AppNotification } from "./types";

type T = (key: string, values?: Record<string, unknown>) => string;

/** The query parameters a deep link may carry (lib/notifications/deepLink.ts reads them). */
export const DEEP_LINK_KEYS = ["thread", "suggestion", "claim", "group"] as const;
export type DeepLinkKey = (typeof DEEP_LINK_KEYS)[number];

export function actorName(n: AppNotification, t: T): string {
    const name = n.actor.label || t("notifications.someone");
    return n.actor.via === "token" ? t("notifications.viaAgent", { name }) : name;
}

/** The i18n key of the row's line (`notifications.kinds.*`). */
export function lineKey(n: AppNotification): string {
    if (n.reason === "mention" && n.kind.startsWith("comment.")) return "notifications.kinds.mention";
    return `notifications.kinds.${n.kind.replace(".", "_")}`;
}

export function line(n: AppNotification, t: T, formatDate: (iso: string) => string): string {
    const due = typeof n.detail.due_at === "string" ? formatDate(n.detail.due_at) : "";
    const state = n.detail.state === "rejected" ? t("notifications.rejected") : t("notifications.verified");
    return t(lineKey(n), { actor: actorName(n, t), name: String(n.detail.name ?? ""), state, date: due });
}

/** Where the row leads: the project with the target focused. */
export function targetLink(n: AppNotification): RouteLocationRaw {
    const params = { projectId: n.project.id };
    const { type, id } = n.target;
    if (type === "project") return { name: "project", params, query: { projectSettings: "danger" } };
    if (type === "group") return { name: "project-verify", params, query: { group: id } };
    return { name: "project-files", params, query: { [type]: id } };
}

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [["day", 86_400], ["hour", 3_600], ["minute", 60]];

/** "5 minutes ago", "gestern", …; under a minute "now". */
export function relativeTime(iso: string, locale: string, now: Date = new Date()): string {
    const seconds = Math.round((new Date(iso).getTime() - now.getTime()) / 1000);
    const fmt = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
    for (const [unit, size] of UNITS) {
        if (Math.abs(seconds) >= size) return fmt.format(Math.round(seconds / size), unit);
    }
    return fmt.format(0, "second");
}
