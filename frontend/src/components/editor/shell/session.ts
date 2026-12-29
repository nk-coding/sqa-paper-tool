/**
 * One open project in the editor: loads the project, its files and latest build,
 * follows project events and builds the {@link EditorContext} that the project shell
 * (ProjectShellView) provides. View-only state (layout, panels) lives here too so it can be remembered.
 */
import { computed, ref, shallowRef, watch, type Ref } from "vue";
import type { EditorContext, ProjectRole } from "@/components/editor/context";
import { shellRouteName } from "@/components/layout/projectShell";
import { sectionById, type SectionId } from "@/components/layout/nav";
import { ApiError, errorText } from "@/lib/api";
import { useCiteLabelsStore } from "@/lib/citeLabels";
import { positionsChanged } from "@/lib/positions/load";
import { useRelatedStore } from "@/components/related/store";
import { findPaper, relatedApi } from "@/lib/relatedApi";
import { projectApi, type ProjectApi, type ShareAuth } from "@/lib/writing/api";
import { gitConflictOf, ProjectEvents, type GitConflict } from "@/lib/writing/events";
import { presenceEntries } from "@/lib/writing/presence";
import { loadPrefs, savePrefs, type EditorLayout } from "@/lib/writing/prefs";
import type { EditorFile, Project, ProjectPatch } from "@/lib/writing/types";
import { router } from "@/router";
import { latexProject } from "../latex/project";
import { setSpellLanguage } from "../latex/spellLang";
import { setProjectTracking } from "@/lib/trackChanges/mode";
import { createDiagramSweep } from "../diagrams/sweep";
import { PdfWindowEditor } from "../pdf/pdfWindowEditor";
import { useBuilds } from "./builds";
import { useCompileTarget } from "./compileTarget";
import { createAnnotationsApi } from "@/lib/annotations/api";
import { useUnresolvedCites } from "../problems/unresolvedCites";
import { EditorRegistry, type OpenEditor } from "./registry";
import { useNavigation } from "./navigation";
import { useTabs } from "./tabs";

const RANK: Record<ProjectRole, number> = { viewer: 0, commenter: 1, editor: 2, owner: 3 };

/** How long Compile waits for just opened files to arrive (ms) before it takes what is known. */
const SYNC_WAIT = 3000;

export interface SessionOptions {
    projectId: string;
    shareToken: string | null;
    guestName: Ref<string | null>;
    user: { name: string; color: string };
    /** Role known before the project loads (from a share link). */
    role?: ProjectRole;
}

/** An open source file (see `openSource`). */
export interface SourceHandle {
    file: EditorFile;
    text: string;
    /** The live document (null: read from the server, e.g. on a phone without an editor; ADR 7). */
    ytext: OpenEditor["ytext"] | null;
    show(from: number, to: number): void;
}

export interface PdfRequest {
    path: string;
    line: number;
    column?: number;
    nonce: number;
}

/** The project's PDF window (router.ts): members by project id, guests by their share link. */
function pdfWindowRoute(projectId: string, shareToken: string | null, from: string) {
    const query = { from };
    return shareToken
        ? { name: "shared-pdf-window", params: { token: shareToken }, query }
        : { name: "project-pdf-window", params: { projectId }, query };
}

/** View state remembered per project. */
function useViewPrefs(projectId: string) {
    const prefs = loadPrefs(projectId);
    const layout = ref<EditorLayout>(prefs.layout);
    /** The project rail's side panel (files, search, history, share) is open. */
    const sidePanel = ref(prefs.sidePanel);
    const problemsOpen = ref(prefs.problemsOpen);
    /** The document shown (null: the project's main file) and the one pinned for *Compile* (compileTarget.ts). */
    const chosenTarget = ref<string | null>(prefs.target);
    const pinnedTarget = ref<string | null>(prefs.pinnedTarget);
    watch([layout, sidePanel, problemsOpen, chosenTarget, pinnedTarget], () =>
        savePrefs(projectId, {
            layout: layout.value, sidePanel: sidePanel.value, problemsOpen: problemsOpen.value,
            target: chosenTarget.value, pinnedTarget: pinnedTarget.value,
        }),
    );
    return { layout, sidePanel, problemsOpen, chosenTarget, pinnedTarget };
}

/**
 * Open a paper item in the project's related-work reader (the reader resolves `?item=`). The ref
 * (`arxiv:…`, DOI, key) is looked up among the project's papers — the loaded related-work list
 * first, else a fresh one; the editor stays alive behind the reader.
 */
async function openPaperItem(projectId: string, auth: ShareAuth, paperRef: string, itemKey?: string): Promise<void> {
    const guest = !!auth.shareToken;
    const store = useRelatedStore();
    let paper = store.projectId === projectId ? findPaper(store.papers, paperRef) : null;
    try {
        paper ??= findPaper(await relatedApi(projectId, auth).list(), paperRef);
    } catch {
        // fall back to the ref itself; the reader says when it does not know it
    }
    const paperId = paper?.id ?? paperRef;
    const params = guest ? { token: auth.shareToken!, paperId } : { projectId, paperId };
    await router.push({ name: shellRouteName("paper", guest), params, query: itemKey ? { item: itemKey } : {} });
}

/** Sections with a view of their own (Related work, Verify, Chat, …) cover the editor: a reveal goes to Files. */
async function showEditorArea(projectId: string, shareToken: string | null): Promise<void> {
    const section = router.currentRoute.value.meta.section as SectionId | undefined;
    if (!section || !sectionById(section).view) return;
    const params = shareToken ? { token: shareToken } : { projectId };
    await router.push({ name: shellRouteName("files", !!shareToken), params }).catch(() => undefined);
}

/** The project row: title, role, main file; loading and patching it. */
function useProjectState(api: ProjectApi, initialRole: ProjectRole | undefined) {
    const project = shallowRef<Project | null>(null);
    const title = ref("");
    const role = ref<ProjectRole>(initialRole ?? "viewer");
    const mainPath = ref("main.tex");
    const error = ref<string | null>(null);
    /** The project does not exist (or is not visible): e.g. an old `/p/:paperId` reader link. */
    const missing = ref(false);

    function setProject(p: Project): void {
        project.value = p;
        title.value = p.title;
        role.value = p.role ?? role.value;
        mainPath.value = p.main_path || "main.tex";
    }

    async function loadProject(): Promise<boolean> {
        try {
            setProject(await api.get());
            return true;
        } catch (err) {
            error.value = errorText(err);
            missing.value = err instanceof ApiError && (err.status === 404 || err.status === 422);
            return false;
        }
    }

    async function updateProject(patch: ProjectPatch): Promise<void> {
        try {
            setProject(await api.update(patch));
        } catch (err) {
            error.value = errorText(err);
        }
    }

    /** The project setting `auto_compile`; writing it patches the project (shared by all members). */
    const autoCompile = computed<boolean>({
        get: () => project.value?.settings?.auto_compile !== false, // on unless switched off
        set: (v) => void updateProject({ settings: { auto_compile: v } }),
    });

    return {
        project, title, role, mainPath, error, missing, loadProject, updateProject, autoCompile,
        canEdit: computed(() => RANK[role.value] >= RANK.editor),
        /** Related-work-only projects have none: no files, compile or PDF. */
        manuscript: computed(() => project.value?.manuscript !== false),
        canComment: computed(() => RANK[role.value] >= RANK.commenter),
    };
}

/** Push conflicts and project-wide presence from the project event stream. */
function useLiveFeeds(events: ProjectEvents, registry: EditorRegistry) {
    const gitConflict = shallowRef<GitConflict | null>(null);
    function listen(): void {
        events.on("git", (e) => {
            const conflict = gitConflictOf(e.data);
            if (conflict) gitConflict.value = conflict;
        });
        events.on("presence", (e) => {
            const entries = presenceEntries(e.data);
            if (entries) registry.projectPresence.value = entries;
        });
    }
    return { gitConflict, listen };
}

/** Re-renders diagram PDFs that are older than their source (`diagrams/sweep.ts`). */
function useDiagramSweep(api: ProjectApi, registry: EditorRegistry, canEdit: Ref<boolean>) {
    return createDiagramSweep({
        canEdit,
        listFiles: () => api.files(),
        upload: (file, path) => api.upload(file, path),
        readSource: async (f) => {
            const open = registry.get(f.id);
            if (open) return open.ytext.toString();
            const res = await fetch(api.rawUrl(f.id, f.updated_at), { credentials: "include" });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            return res.text();
        },
    });
}

/** The shown PDF's citation labels (CiteLabel.vue): loaded for every new build with a PDF. */
function useBuildCiteLabels(api: ProjectApi, builds: ReturnType<typeof useBuilds>): () => void {
    const store = useCiteLabelsStore();
    store.reset();
    const stop = watch(() => builds.pdfBuild.value?.id ?? null, (id) => {
        if (id) void store.load(() => api.citeLabels(builds.target.value));
        else store.reset();
    }, { immediate: true });
    return () => {
        stop();
        store.reset();
    };
}

export function createEditorSession(opts: SessionOptions) {
    const { projectId, guestName } = opts;
    const auth: ShareAuth = { shareToken: opts.shareToken, get guestName() { return guestName.value; } };
    const api = projectApi(projectId, auth);
    const state = useProjectState(api, opts.role);
    const { title, role, mainPath, error, canEdit, canComment } = state;
    const files = ref<EditorFile[]>([]);
    const tabs = useTabs(projectId, files);
    const { chosenTarget, pinnedTarget, ...view } = useViewPrefs(projectId);
    /** The root document compiled and shown here: the open file's, unless one is pinned (compileTarget.ts). */
    const compileTarget = useCompileTarget({
        chosen: chosenTarget, pinned: pinnedTarget, mainPath,
        paths: computed(() => (files.value.length ? files.value.map((f) => f.path) : null)),
        openDocument: () => registry.synced(SYNC_WAIT).then(() => latexProject(ctx).openDocument(compileTarget.target.value)),
    });
    const builds = useBuilds(api, state.autoCompile, compileTarget.target);
    const stopCiteLabels = useBuildCiteLabels(api, builds);
    const registry = new EditorRegistry(opts.user.name);
    const events = new ProjectEvents(api.eventsUrl());
    const feeds = useLiveFeeds(events, registry);
    const pdfWindow = new PdfWindowEditor({
        projectId,
        target: () => builds.target.value,
        url: (from) => router.resolve(pdfWindowRoute(projectId, opts.shareToken, from)).href,
    });
    /** The layout on screen: with the PDF in its own window the source takes the whole width. */
    const shownLayout = computed<EditorLayout>(() => (pdfWindow.detached.value ? "source" : view.layout.value));
    const nav = useNavigation({ files, tabs, registry, layout: view.layout, pdfWindow, showEditorArea: () => showEditorArea(projectId, opts.shareToken) });
    const diagrams = useDiagramSweep(api, registry, canEdit);

    async function refreshFiles(): Promise<void> {
        try {
            files.value = await api.files();
            tabs.reconcile(mainPath.value);
        } catch (err) {
            error.value = errorText(err);
        }
    }

    /** Compile the document shown (a diagram PDF older than its source is written first, so the build includes it). */
    const compileShown = () => diagrams.now().then(builds.compile);
    /** *Compile* in the editor: the open file's document, which is then the one shown. */
    async function compile(): Promise<void> {
        compileTarget.show(await compileTarget.next());
        await compileShown();
    }

    const ctx: EditorContext = {
        projectId, title, role, shareToken: opts.shareToken, guestName, files,
        activeFileId: tabs.activeFileId,
        openFile: nav.openFile, openPath: nav.openPath,
        getEditor: (fileId) => registry.get(fileId ?? tabs.activeFileId.value ?? "")?.editor ?? null,
        getYText: (fileId) => registry.get(fileId)?.ytext ?? null,
        lastBuild: builds.lastBuild,
        compile,
        revealInPdf: nav.revealInPdf,
        onEvent: (type, fn) => events.on(type, fn),
        openPaperItem: (ref, key) => void openPaperItem(projectId, auth, ref, key),
        user: opts.user, canEdit, canComment, mainPath, refreshFiles,
    };

    /** `\cite` keys no .bib defines: warnings in the Problems panel, with their quick fix. */
    const cites = useUnresolvedCites({ api: createAnnotationsApi(ctx), manuscript: state.manuscript, lastBuild: builds.lastBuild, onEvent: ctx.onEvent });

    watch(() => state.project.value?.settings?.spell_lang, (lang) => setSpellLanguage(ctx, lang ?? "off"), { immediate: true });
    watch(() => state.project.value?.settings?.track_changes, (on) => setProjectTracking(ctx, on), { immediate: true });

    async function start(): Promise<void> {
        if (!(await state.loadProject())) return;
        events.on("files", () => {
            void refreshFiles();
            diagrams.soon(); // a new or uploaded .hyl gets its PDF
        });
        events.on("build", (e) => {
            builds.onBuildEvent(e.data);
            diagrams.soon(); // the server builds after every change: an agent's edit to a .hyl too
        });
        events.on("positions", () => positionsChanged());
        feeds.listen();
        cites.listen();
        for (const type of ["project", "members"]) events.on(type, () => void state.loadProject());
        events.start();
        // A manuscript added later (project settings) loads its files and builds then.
        watch(state.manuscript, (on) => on && void Promise.all([refreshFiles(), builds.loadLatest()]).then(diagrams.soon), { immediate: true });
    }

    function dispose(): void {
        events.stop();
        diagrams.stop();
        stopCiteLabels();
        pdfWindow.dispose();
    }

    return {
        ctx, api, project: state.project, manuscript: state.manuscript, missing: state.missing, files, error, tabs, builds, compileTarget, compileShown, registry, ...view,
        cites, pdfWindow, shownLayout, pdfRequest: nav.pdfRequest, revealFromPdf: nav.revealFromPdf, openSource: nav.openSource, showFile: nav.showFile, gitConflict: feeds.gitConflict,
        updateProject: state.updateProject, loadProject: state.loadProject, autoCompile: state.autoCompile,
        start, dispose, refreshFiles,
    };
}

export type EditorSession = ReturnType<typeof createEditorSession>;
