/**
 * The open project's validation groups (ADR 2), shared by the Verify view, the review margin and
 * the claims overview: the groups in order with their progress and sign-off, the ungrouped
 * counts, and the actions on them. Reloaded on `groups` events (managing, sign-off) and on
 * `claims` events (progress and "changed" follow the claims) while anything is attached.
 */
import { defineStore } from "pinia";
import { ref, shallowRef } from "vue";
import { errorText } from "@/lib/api";
import type { AnnotationsApi } from "./api";
import type { AttachSource } from "./store";
import type { GroupProgress, ValidationGroup } from "./types";

type GroupsApi = AnnotationsApi["groups"];
const RELOAD_DELAY_MS = 150;

export const useGroupsStore = defineStore("validationGroups", () => {
    const projectId = ref<string | null>(null);
    const groups = shallowRef<ValidationGroup[]>([]);
    const ungrouped = shallowRef<GroupProgress | null>(null);
    const loaded = ref(false);
    const error = ref<string | null>(null);
    let client: GroupsApi | null = null;
    let offs: (() => void)[] = [];
    let attached = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function reload(): Promise<void> {
        if (!client) return;
        try {
            const out = await client.list();
            groups.value = out.groups;
            ungrouped.value = out.ungrouped;
            error.value = null;
        } catch (err) {
            error.value = errorText(err);
        } finally {
            loaded.value = true;
        }
    }

    function schedule(): void {
        clearTimeout(timer);
        timer = setTimeout(() => void reload(), RELOAD_DELAY_MS);
    }

    function reset(): void {
        offs.forEach((off) => off());
        offs = [];
        clearTimeout(timer);
        groups.value = [];
        ungrouped.value = null;
        loaded.value = false;
        error.value = null;
    }

    /** Start (or share) the project's groups; the returned function releases them. */
    function attach(src: AttachSource, api: GroupsApi): () => void {
        if (projectId.value !== src.projectId || !client) {
            reset();
            projectId.value = src.projectId;
            client = api;
            offs = ["groups", "claims"].map((type) => src.onEvent(type, schedule));
            void reload();
        }
        attached++;
        let done = false;
        return () => {
            if (done) return;
            done = true;
            if (--attached > 0) return;
            reset();
            client = null;
            projectId.value = null;
        };
    }

    function api(): GroupsApi {
        if (!client) throw new Error("validation groups are not attached to a project");
        return client;
    }

    /** Run a change and reload the groups (the event would, a moment later). */
    async function change<T>(fn: (api: GroupsApi) => Promise<T>): Promise<T> {
        const out = await fn(api());
        await reload();
        return out;
    }

    const byId = (id: string | null | undefined) => (id ? (groups.value.find((g) => g.id === id) ?? null) : null);

    return { projectId, groups, ungrouped, loaded, error, attach, reload, change, api, byId };
});
