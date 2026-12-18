/**
 * What the PDF window needs of its project without an editor: the project row (title, main file),
 * the builds of the document shown (the active editor tab's compile target, before one answers the
 * one this browser chose last, else the main file) and the project events that bring new builds.
 * The window follows new builds on its own, also with no editor tab open.
 */
import { computed, ref, shallowRef, type Ref } from "vue";
import { errorText } from "@/lib/api";
import { projectApi, type ShareAuth } from "@/lib/writing/api";
import { ProjectEvents } from "@/lib/writing/events";
import { compileTarget, loadGuestName, loadPrefs } from "@/lib/writing/prefs";
import type { Project } from "@/lib/writing/types";
import { useBuilds, useShownBuild } from "../shell/builds";

export function usePdfWindowProject(opts: { projectId: string; shareToken: string | null; target: Ref<string | null> }) {
    const auth: ShareAuth = { shareToken: opts.shareToken, guestName: loadGuestName() };
    const api = projectApi(opts.projectId, auth);
    const project = shallowRef<Project | null>(null);
    const error = ref<string | null>(null);
    const chosen = loadPrefs(opts.projectId).target;
    const target = computed(() => opts.target.value ?? compileTarget(chosen, project.value?.main_path || "main.tex", null));
    // The window never compiles; the switch is only part of the builds' shape.
    const builds = useBuilds(api, ref(true), target);
    const shown = useShownBuild(builds.pdfBuild);
    const events = new ProjectEvents(api.eventsUrl());

    async function load(): Promise<boolean> {
        try {
            project.value = await api.get();
            return true;
        } catch (err) {
            error.value = errorText(err);
            return false;
        }
    }

    async function start(): Promise<void> {
        if (!(await load())) return;
        events.on("build", (e) => builds.onBuildEvent(e.data));
        for (const type of ["project", "members"]) events.on(type, () => void load());
        events.start();
        await builds.loadLatest();
    }

    return {
        project, error, builds, shown,
        pdfUrl: computed(() => (shown.value ? api.pdfUrl(shown.value.number) : null)),
        start,
        dispose: () => events.stop(),
    };
}
