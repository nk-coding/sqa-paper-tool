/**
 * Whether this browser types with track changes on (docs/develop/track-changes.md).
 *
 * - Every signed-in member from commenter up can track; share-link guests cannot (a tracked change
 *   needs an author who can revise it), so a guest never types while tracking is forced.
 * - Editors switch it per project (the toolbar button, remembered in localStorage); the project
 *   setting `track_changes` ("everyone tracks") forces it on for every member.
 * - Commenters always track: it is the only way they can type at all.
 *
 * `trackState` is the pure rule; `trackMode(ctx)` the reactive state per editor context (the shell
 * feeds the project setting in with `setProjectTracking`).
 */
import { computed, ref, type ComputedRef, type Ref } from "vue";
import type { EditorContext, ProjectRole } from "@/components/editor/context";
import { roleAtLeast } from "@/lib/annotations/roles";
import { STORAGE_KEYS } from "@/lib/storageKeys";

export type TrackForce = "project" | "role" | null;

export interface TrackInput {
    role: ProjectRole | null;
    guest: boolean;
    /** Project setting `track_changes`. */
    project: boolean;
    /** The person's own switch. */
    personal: boolean;
}

export interface TrackState {
    /** Typing becomes tracked changes. */
    on: boolean;
    /** Why it cannot be switched off (null: it can). */
    forced: TrackForce;
    /** Typing changes the text directly. */
    direct: boolean;
    /** May type at all (directly or tracked). */
    writable: boolean;
    /** The person may track (signed-in member ≥ commenter). */
    available: boolean;
}

export function trackState(i: TrackInput): TrackState {
    const available = !i.guest && roleAtLeast(i.role, "commenter");
    const editor = roleAtLeast(i.role, "editor");
    const forced: TrackForce = !editor ? "role" : i.project ? "project" : null;
    const on = forced !== null || (available && i.personal);
    const direct = editor && !on;
    return { on, forced: available || i.project ? forced : null, direct, writable: direct || (on && available), available };
}

export interface TrackMode {
    personal: Ref<boolean>;
    project: Ref<boolean>;
    state: ComputedRef<TrackState>;
    set(on: boolean): void;
}

const modes = new WeakMap<EditorContext, TrackMode>();
const storageKey = (projectId: string) => `${STORAGE_KEYS.trackChangesPrefix}${projectId}`;

function remembered(projectId: string): boolean {
    try {
        return localStorage.getItem(storageKey(projectId)) === "1";
    } catch {
        return false;
    }
}

/** The track-changes state of a project in this browser (one per editor context). */
export function trackMode(ctx: EditorContext): TrackMode {
    let mode = modes.get(ctx);
    if (mode) return mode;
    const personal = ref(remembered(ctx.projectId));
    const project = ref(false);
    const state = computed(() => trackState({ role: ctx.role.value, guest: !!ctx.shareToken, project: project.value, personal: personal.value }));
    const set = (on: boolean) => {
        personal.value = on;
        try {
            localStorage.setItem(storageKey(ctx.projectId), on ? "1" : "0");
        } catch {
            /* private mode: the switch lasts for the page */
        }
    };
    mode = { personal, project, state, set };
    modes.set(ctx, mode);
    return mode;
}

/** The shell feeds the project setting `settings.track_changes` in here. */
export function setProjectTracking(ctx: EditorContext, value: unknown): void {
    trackMode(ctx).project.value = value === true;
}
