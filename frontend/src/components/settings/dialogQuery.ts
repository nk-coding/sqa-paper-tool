/**
 * The settings dialogs are addressed by a query parameter of the page they open over
 * (decision 2026-12-11: settings are dialogs, not pages), so they stay deep-linkable:
 *
 * - `?settings=account|notifications|appearance|git|tokens|about` — the global settings (SettingsDialog, App.vue);
 *   the old `/settings[/<section>]` redirects to the current page with it.
 * - `?projectSettings=general|manuscript|review|notifications|tokens|export|danger` — a project's settings
 *   (ProjectSettingsDialog, project rail); the old `/p/:id/settings[/<section>]` redirects to the project with it.
 */
import { computed, type Component } from "vue";
import { useRoute, useRouter, type LocationQuery, type RouteLocationRaw } from "vue-router";

export const SETTINGS_QUERY = "settings";
export const SETTINGS_SECTIONS = ["account", "notifications", "appearance", "git", "tokens", "about"] as const;
export type SettingsSection = (typeof SETTINGS_SECTIONS)[number];

export const PROJECT_SETTINGS_QUERY = "projectSettings";
export const PROJECT_SETTINGS_SECTIONS = ["general", "manuscript", "review", "notifications", "tokens", "export", "danger"] as const;
export type ProjectSettingsSection = (typeof PROJECT_SETTINGS_SECTIONS)[number];

/** One section of a settings dialog (its tab in SettingsFrame). */
export interface FrameSection<Id extends string> {
    id: Id;
    label: string;
    icon: Component;
}

/** `query` with the dialog `key` set to `section` (or removed when `section` is null). */
export function withDialog(query: LocationQuery, key: string, section: string | null): LocationQuery {
    const next = { ...query };
    if (section === null) delete next[key];
    else next[key] = section;
    return next;
}

/** A member's link to a project with its settings dialog open at `section` (e.g. from the global token list). */
export function projectSettingsLink(projectId: string, section: ProjectSettingsSection = "general"): RouteLocationRaw {
    return { name: "project", params: { projectId }, query: { [PROJECT_SETTINGS_QUERY]: section } };
}

/** The section a query value names, the first one for an empty or unknown value. */
export function sectionOf<S extends string>(value: unknown, sections: readonly S[]): S {
    const v = Array.isArray(value) ? value[0] : value;
    return sections.includes(v as S) ? (v as S) : sections[0];
}

/**
 * Open state and section of the dialog behind query parameter `key`. Opening, switching sections
 * and closing replace the current history entry (no history entry per tab click).
 */
export function useQueryDialog<S extends string>(key: string, sections: () => readonly S[]) {
    const route = useRoute();
    const router = useRouter();
    const set = (section: string | null) => void router.replace({ query: withDialog(route.query, key, section) });

    const open = computed({
        get: () => key in route.query,
        set: (v: boolean) => set(v ? section.value : null),
    });
    const section = computed<S>({
        get: () => sectionOf(route.query[key], sections()),
        set: (s) => set(s),
    });
    /** A link to the current page with the dialog open at `s`. */
    const link = (s: S = sections()[0]): RouteLocationRaw => ({ query: withDialog(route.query, key, s) });
    return { open, section, link };
}
