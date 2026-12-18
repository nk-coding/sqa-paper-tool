/**
 * Personal project tags on the project list (docs/develop/data-model.md, "Personal project tags"):
 * each user tags projects for themselves, nobody else sees them. Pure helpers for the list: the
 * colour palette, the "carries every selected tag" filter, grouping by tag and the view remembered in
 * this browser per user (selected tags, grouping, collapsed groups).
 */
import { STORAGE_KEYS } from "@/lib/storageKeys";

/** The fixed palette (backend projects/tags.py COLOURS); `--color-tag-*` in index.css. */
export const TAG_COLOURS = ["grey", "blue", "green", "amber", "red", "violet"] as const;
export type TagColour = (typeof TAG_COLOURS)[number];

export interface ProjectTag {
    id: string;
    name: string;
    colour: TagColour;
}

/** A tag in the manage dialog: how many of the user's projects carry it. */
export interface ProjectTagUse extends ProjectTag {
    projects: number;
}

/** Literal classes, so Tailwind generates them. */
export const TAG_DOT: Record<TagColour, string> = {
    grey: "bg-tag-grey",
    blue: "bg-tag-blue",
    green: "bg-tag-green",
    amber: "bg-tag-amber",
    red: "bg-tag-red",
    violet: "bg-tag-violet",
};

/** The colour a new tag starts with: the first one the user uses least. */
export function nextColour(tags: readonly ProjectTag[]): TagColour {
    const uses = (c: TagColour) => tags.filter((t) => t.colour === c).length;
    return TAG_COLOURS.reduce((best, c) => (uses(c) < uses(best) ? c : best), TAG_COLOURS[0]);
}

type Tagged = { tags?: ProjectTag[] };

/** The projects that carry every selected tag (none selected: all of them). */
export function withEveryTag<T extends Tagged>(projects: T[], selected: readonly string[]): T[] {
    if (!selected.length) return projects;
    return projects.filter((p) => selected.every((id) => p.tags?.some((t) => t.id === id)));
}

export const UNTAGGED = "untagged";

export interface TagGroup<T> {
    /** The tag's id, or {@link UNTAGGED}. */
    key: string;
    tag: ProjectTag | null;
    projects: T[];
}

/** One group per tag in the order of `tags` (a project shows under each of its tags), the untagged
 *  projects last; groups without projects are left out. */
export function groupByTag<T extends Tagged>(projects: T[], tags: readonly ProjectTag[]): TagGroup<T>[] {
    const groups: TagGroup<T>[] = tags.map((tag) => ({
        key: tag.id, tag, projects: projects.filter((p) => p.tags?.some((t) => t.id === tag.id)),
    }));
    groups.push({ key: UNTAGGED, tag: null, projects: projects.filter((p) => !p.tags?.length) });
    return groups.filter((g) => g.projects.length);
}

/** What the list remembers in this browser, per user. */
export interface TagView {
    selected: string[];
    grouped: boolean;
    collapsed: string[];
}

const EMPTY_VIEW: TagView = { selected: [], grouped: false, collapsed: [] };
const strings = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);

export function loadTagView(userId: string, storage: Storage = localStorage): TagView {
    try {
        const raw = JSON.parse(storage.getItem(STORAGE_KEYS.projectTagViewPrefix + userId) ?? "null");
        if (!raw || typeof raw !== "object") return { ...EMPTY_VIEW };
        return { selected: strings(raw.selected), grouped: raw.grouped === true, collapsed: strings(raw.collapsed) };
    } catch {
        return { ...EMPTY_VIEW };
    }
}

export function saveTagView(userId: string, view: TagView, storage: Storage = localStorage): void {
    try {
        storage.setItem(STORAGE_KEYS.projectTagViewPrefix + userId, JSON.stringify(view));
    } catch {
        /* storage full or blocked: the view is simply not remembered */
    }
}

/** Drops selected and collapsed ids of tags that no longer exist (deleted, or in another browser). */
export function pruneTagView(view: TagView, tags: readonly ProjectTag[]): TagView {
    const ids = new Set([...tags.map((t) => t.id), UNTAGGED]);
    return { ...view, selected: view.selected.filter((id) => ids.has(id)), collapsed: view.collapsed.filter((id) => ids.has(id)) };
}
