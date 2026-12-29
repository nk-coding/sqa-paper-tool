/**
 * Builds of a project: the latest build (with diagnostics), the latest one with a PDF, compiling
 * on request, and following builds started elsewhere (project events).
 *
 * Automatic builds after edits are made by the server (backend `builds/auto.py`: at once after a
 * finished change such as a paste, an upload or a diagram export, ~1 s after the last keystroke;
 * the switch is the project setting `auto_compile`), not by the browser:
 * one place decides, so two open browsers never compile the same change twice, and pushes,
 * agent edits or a closed tab still get their PDF. Its `build` events set `lastBuild` to the
 * running build, which is what the status pill shows as "Compiling". Opening the project reads the
 * build list, which makes a stale project build at once (docs/develop/compile.md).
 *
 * Everything is per compile target (`target`: the project's main file or another root document
 * this browser chose): the list, compiles and the build events of other targets are filtered out.
 */
import { computed, ref, shallowRef, watch, type Ref } from "vue";
import { errorText } from "@/lib/api";
import type { ProjectApi } from "@/lib/writing/api";
import type { Build } from "@/lib/writing/types";

/** How far back the first load looks for a build with a PDF (a newer one may be running or have failed). */
const PDF_LOOKBACK = 20;

/** Whether `next` (from an answer that may arrive late) replaces `current`: never an older build, and
 *  never the running state of a build that is already known as finished. */
export function newerBuild(current: Build | null, next: Build): boolean {
    if (!current || next.number > current.number) return true;
    return next.number === current.number && !(next.status === "running" && current.status !== "running");
}

/** `autoCompile`: writable, backed by the project's settings (see session.ts); `target`: the main file
 *  of the builds shown and compiled here. */
export function useBuilds(api: ProjectApi, autoCompile: Ref<boolean>, target: Ref<string>) {
    const lastBuild = shallowRef<Build | null>(null);
    /** The newest build that produced a PDF: the PDF pane keeps showing it while a newer build runs or failed. */
    const pdfBuild = shallowRef<Build | null>(null);
    /** A compile requested from this browser is in flight. */
    const compiling = ref(false);
    /** Some build of the project runs (ours or one started elsewhere, e.g. the automatic build). */
    const running = computed(() => compiling.value || lastBuild.value?.status === "running");
    const error = ref<string | null>(null);
    let queued = false;

    function accept(build: Build): void {
        if (!newerBuild(lastBuild.value, build)) return;
        lastBuild.value = build;
        if (build.pdf_url && newerBuild(pdfBuild.value, build)) pdfBuild.value = build;
    }

    /** A build with its diagnostics (the compile answer and the list may come without). */
    async function withDiagnostics(build: Build): Promise<Build> {
        if (build.diagnostics || build.status === "running") return build;
        try {
            return await api.build(build.number);
        } catch {
            return build;
        }
    }

    /** Through the list, not `builds/latest`: before the first build that would be a 404 in the console.
     *  The first load also finds the newest build with a PDF. */
    async function loadLatest(): Promise<void> {
        try {
            const wanted = target.value;
            const list = await api.builds(pdfBuild.value ? 1 : PDF_LOOKBACK, wanted);
            if (wanted !== target.value) return; // switched meanwhile
            const withPdf = list.find((b) => b.pdf_url);
            if (withPdf && newerBuild(pdfBuild.value, withPdf)) pdfBuild.value = withPdf;
            if (list[0]) accept(await withDiagnostics(list[0]));
        } catch (err) {
            error.value = errorText(err);
        }
    }

    async function compile(): Promise<void> {
        if (compiling.value) {
            queued = true;
            return;
        }
        compiling.value = true;
        error.value = null;
        try {
            const wanted = target.value;
            const build = await withDiagnostics(await api.compile(wanted));
            if (wanted === target.value) accept(build);
        } catch (err) {
            error.value = errorText(err);
        } finally {
            compiling.value = false;
        }
        if (queued) {
            queued = false;
            await compile();
        }
    }

    /** A build event from the server: load it unless it is the one we already have. */
    function onBuildEvent(data: Record<string, unknown>): void {
        if (typeof data.main_path === "string" && data.main_path !== target.value) return;
        const n = typeof data.number === "number" ? data.number : null;
        if (compiling.value || (n !== null && lastBuild.value && n <= lastBuild.value.number && lastBuild.value.status !== "running")) return;
        void loadLatest();
    }

    /** Another target: start over with its builds. */
    watch(target, () => {
        lastBuild.value = null;
        pdfBuild.value = null;
        error.value = null;
        void loadLatest();
    });

    return { lastBuild, pdfBuild, shown: useShownBuild(pdfBuild), target, compiling, running, error, autoCompile, loadLatest, compile, onBuildEvent };
}

export type Builds = ReturnType<typeof useBuilds>;

/** The build whose PDF is shown: the latest one that has a PDF; it stays while a newer one runs or
 *  failed, and after a switch of the compile target until that target has a PDF. */
function useShownBuild(pdfBuild: Ref<Build | null>): Ref<Build | null> {
    const shown = shallowRef<Build | null>(null);
    watch(pdfBuild, (b) => {
        if (b?.pdf_url) shown.value = b;
    }, { immediate: true });
    return shown;
}
