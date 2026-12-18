/**
 * Automatic archiving, per project, the owner opts in (backend projects/auto_archive.py,
 * docs/develop/data-model.md "Automatic archiving"): bounds of the setting and when to warn in the list.
 */
export const AUTO_ARCHIVE_MIN_DAYS = 14;
export const AUTO_ARCHIVE_MAX_DAYS = 3650;
export const AUTO_ARCHIVE_DEFAULT_DAYS = 180;
/** The project list shows "archives in N days" from this many days before. */
export const AUTO_ARCHIVE_SOON_DAYS = 14;

const DAY_MS = 86_400_000;

/** Whole days from `now` until the project is archived automatically (0 = at the next hourly run), or
 *  null when that is further off than {@link AUTO_ARCHIVE_SOON_DAYS}, or automatic archiving is off. */
export function archivesInDays(dueAt: string | null | undefined, now = new Date()): number | null {
    if (!dueAt) return null;
    const due = new Date(dueAt).getTime();
    if (Number.isNaN(due)) return null;
    const days = Math.max(0, Math.ceil((due - now.getTime()) / DAY_MS));
    return days <= AUTO_ARCHIVE_SOON_DAYS ? days : null;
}
