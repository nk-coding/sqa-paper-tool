/** Small display helpers shared by the shell views. */

/** "20.10.2026, 14:32" / "Oct 20, 2026, 2:32 PM" — empty for missing/invalid input. */
export function formatDateTime(iso: string | null | undefined, locale: string): string {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    return new Intl.DateTimeFormat(locale === "de" ? "de-DE" : "en-US", {
        dateStyle: "medium",
        timeStyle: "short",
    }).format(d);
}

/** Date only, for dense list rows. Same-day dates show the time instead. */
export function formatShortDate(iso: string | null | undefined, locale: string, now = new Date()): string {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    const tag = locale === "de" ? "de-DE" : "en-US";
    if (d.toDateString() === now.toDateString()) {
        return new Intl.DateTimeFormat(tag, { timeStyle: "short" }).format(d);
    }
    return new Intl.DateTimeFormat(tag, { dateStyle: "medium" }).format(d);
}

/** "1,2 MB" */
export function formatBytes(size: number, locale: string): string {
    const units = ["B", "KB", "MB", "GB"];
    let v = size;
    let i = 0;
    while (v >= 1024 && i < units.length - 1) {
        v /= 1024;
        i++;
    }
    const n = new Intl.NumberFormat(locale === "de" ? "de-DE" : "en-US", {
        maximumFractionDigits: i === 0 ? 0 : 1,
    }).format(v);
    return `${n} ${units[i]}`;
}
