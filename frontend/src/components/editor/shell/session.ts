/**
 * One open project in the editor: loads the project, its files and latest build,
 * follows project events and builds the {@link EditorContext} that the project shell
 * (ProjectShellView) provides. View-only state (layout, panels) lives here too so it can be remembered.
 */
import { computed, ref, shallowRef, watch, type Ref } from "vue";
import type { EditorContext, ProjectRole, Reveal } from "@/components/editor/context";
import { shellRouteName } from "@/components/layout/projectShell";
import { ApiError, errorText } from "@/lib/api";
import { positionsChanged } from "@/lib/positions/load";
import { useRelatedStore } from "@/components/related/store";
import { findPaper, relatedApi } from "@/lib/relatedApi";
import { projectApi, type ProjectApi, type ShareAuth } from "@/lib/writing/api";
import { gitConflictOf, ProjectEvents, type GitConflict } from "@/lib/writing/events";
import { presenceEntries } from "@/lib/writing/presence";
import { compileTarget, loadPrefs, savePrefs, type EditorLayout } from "@/lib/writing/prefs";
import { findByPath } from "@/lib/writing/tree";
import type { EditorFile, Project, ProjectPatch } from "@/lib/writing/types";
import { router } from "@/router";
import { useNavHistory } from "@/stores/navHistory";
import { setSpellLanguage } from "../latex/spellLang";
import { setProjectTracking } from "@/lib/trackChanges/mode";
import { createDiagramSweep } from "../diagrams/sweep";
import { PdfWindowEditor } from "../pdf/pdfWindowEditor";
import { useBuilds } from "./builds";
import { EditorRegistry, type OpenEditor } from "./registry";
import { applyReveal, revealFromPdfText } from "./reveal";
import { useTabs, type Tabs } from "./tabs";

const RANK: Record<ProjectRole, number> = { viewer: 0, commenter: 1, editor: 2, owner: 3 };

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
    ytext: OpenEditor["ytext"];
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
    /** The chosen compile target (null: the project's main file); see `target` in the session. */
    const chosenTarget = ref<string | null>(prefs.target);
    watch([layout, sidePanel, problemsOpen, chosenTarget], () =>
        savePrefs(projectId, {
            layout: layout.value, sidePanel: sidePanel.value, problemsOpen: problemsOpen.value, target: chosenTarget.value,
        }),
    );
    return { layout, sidePanel, problemsOpen, chosenTarget };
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

/**
 * Opening files at positions, forward and inverse search. Every reveal is a jump in the navigation
 * history (stores/navHistory.ts): the place left and the place reached become entries.
 */
function useNavigation(files: Ref<EditorFile[]>, tabs: Tabs, registry: EditorRegistry, layout: Ref<EditorLayout>, pdfWindow: PdfWindowEditor) {
    const pdfRequest = shallowRef<PdfRequest | null>(null);
    let nonce = 0;

    /** Open the tab and apply the reveal once the file's text is there (without recording history). */
    /** Open a file's tab (the *PDF* layout turns into *Both*, unless `keepLayout`) and reveal a place in it. */
    async function showFile(fileId: string, reveal?: Reveal, keepLayout = false): Promise<void> {
        const file = files.value.find((f) => f.id === fileId);
        if (!file || file.kind === "folder") return;
        tabs.open(fileId);
        if (layout.value === "pdf" && !keepLayout) layout.value = "both";
        if (!reveal || file.kind !== "text") return;
        const ed = await registry.waitFor(fileId);
        await ed.synced;
        applyReveal(ed.editor, reveal);
    }

    function openFile(fileId: string, reveal?: Reveal): void {
        if (reveal) void useNavHistory().jump(() => showFile(fileId, reveal));
        else void showFile(fileId);
    }

    function openPath(path: string, reveal?: Reveal): void {
        const file = findByPath(files.value, path);
        if (file) openFile(file.id, reveal);
    }

    /** Inverse search: open the file at the line, the column refined by the clicked text. */
    async function revealFromPdf(path: string, line: number, before: string, after: string): Promise<void> {
        const file = findByPath(files.value, path);
        if (!file) return;
        await useNavHistory().jump(async () => {
            await showFile(file.id);
            const ed = await registry.waitFor(file.id);
            await ed.synced;
            const model = ed.editor.getModel();
            if (model) applyReveal(ed.editor, revealFromPdfText(model, line, before, after));
        });
    }

    /**
     * Open a source file for work that starts in the PDF (a comment on a PDF selection): its tab
     * shown (the PDF-only layout turns side by side) as a jump in the history, its text synced.
     * `show` puts the cursor at `from` and scrolls `from`..`to` into view without selecting it.
     */
    /**
     * Open a text file's editor and hand out its synced text. `background`: the layout stays (in *PDF*
     * the editor opens in the collapsed source pane, for a draft the rail beside the PDF completes).
     */
    async function openSource(path: string, opts: { background?: boolean } = {}): Promise<SourceHandle | null> {
        const file = findByPath(files.value, path);
        if (!file || file.kind !== "text") return null;
        const load = async (): Promise<SourceHandle | null> => {
            await showFile(file.id, undefined, opts.background);
            const ed = await registry.waitFor(file.id);
            await ed.synced;
            const model = ed.editor.getModel();
            if (!model) return null;
            const show = (from: number, to: number) => {
                const a = model.getPositionAt(from);
                const b = model.getPositionAt(to);
                ed.editor.setPosition(a);
                ed.editor.revealRangeInCenterIfOutsideViewport({
                    startLineNumber: a.lineNumber, startColumn: a.column, endLineNumber: b.lineNumber, endColumn: b.column,
                });
            };
            return { file, text: model.getValue(), ytext: ed.ytext, show };
        };
        // The history stops waiting for a slow jump; the caller still gets the file once it is there.
        let work: Promise<SourceHandle | null> = Promise.resolve(null);
        await useNavHistory().jump(() => (work = load()));
        return work;
    }

    /** Forward search; with the PDF in its own window that window shows it (the layout stays). */
    function revealInPdf(path: string, line: number, column?: number): void {
        if (pdfWindow.detached.value) pdfWindow.focusWindow();
        else if (layout.value === "source") layout.value = "both";
        useNavHistory().recordJump(); // the PDF page the search lands on is the new entry
        pdfRequest.value = { path, line, column, nonce: ++nonce };
    }

    return { pdfRequest, showFile, openFile, openPath, revealFromPdf, revealInPdf, openSource };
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
        /** Related-work-only projects have none: no files, compile or PDF (docs/REORG.md §1). */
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

export function createEditorSession(opts: SessionOptions) {
    const { projectId, guestName } = opts;
    const auth: ShareAuth = { shareToken: opts.shareToken, get guestName() { return guestName.value; } };
    const api = projectApi(projectId, auth);
    const state = useProjectState(api, opts.role);
    const { title, role, mainPath, error, canEdit, canComment } = state;
    const files = ref<EditorFile[]>([]);
    const tabs = useTabs(projectId, files);
    const view = useViewPrefs(projectId);
    /** The root document compiled and shown here: the chosen one while it exists, else the main file. */
    const target = computed(() =>
        compileTarget(view.chosenTarget.value, mainPath.value, files.value.length ? files.value.map((f) => f.path) : null),
    );
    const builds = useBuilds(api, state.autoCompile, target);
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
    const nav = useNavigation(files, tabs, registry, view.layout, pdfWindow);
    const diagrams = useDiagramSweep(api, registry, canEdit);

    async function refreshFiles(): Promise<void> {
        try {
            files.value = await api.files();
            tabs.reconcile(mainPath.value);
        } catch (err) {
            error.value = errorText(err);
        }
    }

    const ctx: EditorContext = {
        projectId, title, role, shareToken: opts.shareToken, guestName, files,
        activeFileId: tabs.activeFileId,
        openFile: nav.openFile, openPath: nav.openPath,
        getEditor: (fileId) => registry.get(fileId ?? tabs.activeFileId.value ?? "")?.editor ?? null,
        getYText: (fileId) => registry.get(fileId)?.ytext ?? null,
        lastBuild: builds.lastBuild,
        // A diagram PDF older than its source is written first, so the build includes it.
        compile: () => diagrams.now().then(builds.compile),
        revealInPdf: nav.revealInPdf,
        onEvent: (type, fn) => events.on(type, fn),
        openPaperItem: (ref, key) => void openPaperItem(projectId, auth, ref, key),
        user: opts.user, canEdit, canComment, mainPath, refreshFiles,
    };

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
        for (const type of ["project", "members"]) events.on(type, () => void state.loadProject());
        events.start();
        // A manuscript added later (project settings) loads its files and builds then.
        watch(state.manuscript, (on) => on && void Promise.all([refreshFiles(), builds.loadLatest()]).then(diagrams.soon), { immediate: true });
    }

    function dispose(): void {
        events.stop();
        diagrams.stop();
        pdfWindow.dispose();
    }

    return {
        ctx, api, project: state.project, manuscript: state.manuscript, missing: state.missing, files, error, tabs, builds, registry, ...view,
        pdfWindow, shownLayout, pdfRequest: nav.pdfRequest, revealFromPdf: nav.revealFromPdf, openSource: nav.openSource, showFile: nav.showFile, gitConflict: feeds.gitConflict,
        updateProject: state.updateProject, loadProject: state.loadProject, autoCompile: state.autoCompile,
        start, dispose, refreshFiles,
    };
}

export type EditorSession = ReturnType<typeof createEditorSession>;
