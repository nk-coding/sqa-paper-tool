/**
 * The file tree's state and behaviour, in one place (ported from mpa-corpus `ProjectFileTree`):
 * which folders are open (kept per project, `openFolders.ts`), which row has the keyboard, the row being renamed, what is being
 * named, what is being dragged and where it would land. The rows read it through
 * {@link fileTreeKey}; `FileTree.vue` only draws it.
 *
 * Opening does NOT follow the focus: the arrows move the tab stop, Enter (or a click) opens a
 * file, so walking the tree does not open a tab per row.
 */
import { computed, nextTick, ref, watch, type Ref } from "vue";
import type { EditorFile } from "@/lib/writing/types";
import { ancestorDirs, buildTree, dirName, joinPath, treeIndex, type TreeNode } from "@/lib/writing/tree";
import { loadPrefs, savePrefs } from "@/lib/writing/prefs";
import type { EditorSession } from "../shell/session";
import { useOpenFolders, type OpenFolders } from "./openFolders";
import type { TreeActions } from "./treeActions";
import {
    canMoveInto, carriesFiles, dropDirOf, rowOrder, visibleRows, type Creating, type FileTreeContext, type NodeAction,
} from "./treeContext";

/** The rows on screen and the one with the keyboard. */
function useTreeFocus(root: Ref<HTMLElement | null>, order: Ref<string[]>) {
    const focusPath = ref<string | null>(null);

    function rowEl(path: string): HTMLElement | null {
        return root.value?.querySelector<HTMLElement>(`[data-tree="row"][data-path="${CSS.escape(path)}"]`) ?? null;
    }

    /** Give a row the keyboard (once it is drawn: it may have just been revealed). */
    function focusRow(path: string | null): void {
        if (path === null || !order.value.includes(path)) return;
        focusPath.value = path;
        void nextTick(() => {
            const el = rowEl(path);
            el?.focus({ preventScroll: true });
            el?.scrollIntoView({ block: "nearest" });
        });
    }

    /** The row the keys are about: the focused one, else the tab stop, else the first. */
    function currentPath(): string | null {
        const active = document.activeElement as HTMLElement | null;
        if (active?.dataset.tree === "row" && root.value?.contains(active)) return active.dataset.path ?? null;
        if (focusPath.value !== null && order.value.includes(focusPath.value)) return focusPath.value;
        return order.value[0] ?? null;
    }

    return { focusPath, rowEl, focusRow, currentPath };
}

/** Desktop files and rows dragged onto a folder (or the empty area, "" = the root). */
function useTreeDrop(session: EditorSession, actions: TreeActions, open: (dir: string) => void, folders: OpenFolders) {
    const dragging = ref<TreeNode | null>(null);
    const dropDir = ref<string | null>(null);

    function accepts(event: DragEvent, dir: string): boolean {
        return carriesFiles(event) ? session.ctx.canEdit.value : canMoveInto(dragging.value, dir);
    }

    function dragOver(event: DragEvent, dir: string): void {
        if (!accepts(event, dir)) {
            dropDir.value = null;
            return;
        }
        event.preventDefault();
        if (event.dataTransfer) event.dataTransfer.dropEffect = carriesFiles(event) ? "copy" : "move";
        dropDir.value = dir;
    }

    /** Whatever lands in a folder opens it, or the row would vanish from view. */
    function drop(event: DragEvent, dir: string): void {
        const dragged = dragging.value;
        const ok = accepts(event, dir);
        dragging.value = null;
        dropDir.value = null;
        if (!ok) return;
        event.preventDefault();
        open(dir);
        const files = Array.from(event.dataTransfer?.files ?? []);
        if (files.length) void actions.upload(files, dir);
        else if (dragged?.file) void actions.move(dragged.file, dir).then((moved) => moved && folders.moved(dragged.path, joinPath(dir, dragged.name)));
    }

    return { dragging, dropDir, dragOver, drop };
}

/** Renaming a row and naming a new file or folder in place, instead of dialogs. */
function useTreeNaming(session: EditorSession, actions: TreeActions, show: { reveal(path: string): void; open(dir: string): void; folders: OpenFolders }, focusRow: (path: string | null) => void) {
    const renamingPath = ref<string | null>(null);
    const creating = ref<Creating | null>(null);

    function startRename(node: TreeNode): void {
        creating.value = null;
        show.reveal(node.path);
        renamingPath.value = node.path;
    }

    /** The folder is opened first: a field inside something folded shut is one nobody sees. */
    function startCreate(dir: string, type: Creating["type"]): void {
        if (!session.ctx.canEdit.value) return;
        renamingPath.value = null;
        show.open(dir);
        creating.value = { dir, type };
    }

    function endRename(node: TreeNode, name?: string): void {
        renamingPath.value = null;
        // The focus came from the field that is about to disappear.
        focusRow(node.path);
        if (name === undefined || name === node.name || !node.file) return;
        const path = joinPath(dirName(node.path), name);
        void actions.rename(node.file, name).then((ok) => {
            if (!ok) return;
            show.folders.moved(node.path, path);
            focusRow(path);
        });
    }

    function endCreate(name?: string): void {
        const where = creating.value;
        creating.value = null;
        if (!where || !name) return;
        const path = joinPath(where.dir, name);
        void actions.create(where.type, where.dir, name).then((ok) => {
            if (!ok || where.type !== "folder") return;
            show.reveal(path); // the name may be a path ("figures/raw")
            focusRow(path);
        });
    }

    return { renamingPath, creating, startRename, startCreate, endRename, endCreate };
}

export function useFileTree(session: EditorSession, actions: TreeActions, root: Ref<HTMLElement | null>, requestUpload: (dir: string) => void) {
    const nodes = computed(() => buildTree(session.files.value));
    const byPath = computed(() => treeIndex(nodes.value));
    const folders = useOpenFolders(session.ctx.projectId);
    const deleting = ref<EditorFile | null>(null);
    /** The .bib whose *Move to Literature* dialog is open. */
    const movingBib = ref<EditorFile | null>(null);

    /** Open every folder `path` hangs in, so its row can be seen. */
    const reveal = (path: string) => folders.set(ancestorDirs(path), true);
    /** Open a folder and everything it hangs in ("" = the root, always open). */
    const open = (dir: string) => {
        if (dir) folders.set([...ancestorDirs(dir), dir], true);
    };

    const naming = useTreeNaming(session, actions, { reveal, open, folders }, (p) => focus.focusRow(p));
    const rows = computed(() => visibleRows(nodes.value, folders.open.value, naming.creating.value));
    const order = computed(() => rowOrder(rows.value));
    const focus = useTreeFocus(root, order);
    const drag = useTreeDrop(session, actions, open, folders);
    const activePath = computed(() => session.files.value.find((f) => f.id === session.tabs.activeFileId.value)?.path ?? null);

    watchFocus(order, activePath, focus.focusPath);
    watchActive(session.ctx.projectId, activePath, reveal, focus);

    const context = treeContext({ session, byPath, nodes, folders, activePath, focus, naming, drag, deleting, movingBib, requestUpload });
    return { context, nodes, rows, order, byPath, deleting, movingBib, focus, naming, drag };
}

/** The tab stop stays on a drawn row: a row that went away (deleted, or folded into its folder)
 *  hands it to the nearest folder still drawn, else to the active file, else the first row. */
function watchFocus(order: Ref<string[]>, activePath: Ref<string | null>, focusPath: Ref<string | null>): void {
    watch(order, (paths) => {
        const here = focusPath.value;
        if (here !== null && paths.includes(here)) return;
        const folder = here === null ? undefined : ancestorDirs(here).reverse().find((d) => paths.includes(d));
        const active = activePath.value !== null && paths.includes(activePath.value) ? activePath.value : undefined;
        focusPath.value = folder ?? active ?? paths[0] ?? null;
    }, { immediate: true });
}

/** The active file's row is revealed (its folders opened) and scrolled into view once per
 *  change of the active file, not after every reload of the list, and not again when the tree or the
 *  page is opened anew with the same file: folders closed since then stay closed. */
function watchActive(projectId: string, activePath: Ref<string | null>, reveal: (path: string) => void, focus: ReturnType<typeof useTreeFocus>): void {
    let first = true;
    watch(activePath, (path) => {
        if (path === null) return;
        const again = first && loadPrefs(projectId).revealed === path;
        first = false;
        if (again) return;
        reveal(path);
        savePrefs(projectId, { revealed: path });
        focus.focusPath.value = path;
        void nextTick(() => focus.rowEl(path)?.scrollIntoView({ block: "nearest" }));
    }, { immediate: true });
}

interface ContextParts {
    session: EditorSession;
    byPath: Ref<Map<string, TreeNode>>;
    nodes: Ref<TreeNode[]>;
    folders: OpenFolders;
    activePath: Ref<string | null>;
    focus: ReturnType<typeof useTreeFocus>;
    naming: ReturnType<typeof useTreeNaming>;
    drag: ReturnType<typeof useTreeDrop>;
    deleting: Ref<EditorFile | null>;
    movingBib: Ref<EditorFile | null>;
    requestUpload(dir: string): void;
}

/** What the rows see. A menu entry of a FOLDER acts inside it; of a file, beside it (in the
 *  folder it sits in); of the empty area, at the root. */
function treeContext(p: ContextParts): FileTreeContext {
    const { session, focus, naming, drag } = p;
    const mutable = (node: TreeNode) => session.ctx.canEdit.value && !!node.file && !node.file.generated;
    const movableBib = (node: TreeNode) => mutable(node) && !session.ctx.shareToken && !node.isFolder && node.path.toLowerCase().endsWith(".bib");
    const isOpen = (node: TreeNode) => node.isFolder && p.folders.open.value.has(node.path);
    const setOpen = (node: TreeNode, open: boolean) => p.folders.set([node.path], open);
    const openMenu = ref<string | null>(null);
    const setMenu = (key: string, open: boolean) => {
        if (open) openMenu.value = key;
        else if (openMenu.value === key) openMenu.value = null;
    };
    const actions: Record<NodeAction, (node: TreeNode | null) => void> = {
        newFile: (node) => naming.startCreate(node ? dropDirOf(node) : "", "text"),
        newHylimo: (node) => naming.startCreate(node ? dropDirOf(node) : "", "hylimo"),
        newDrawio: (node) => naming.startCreate(node ? dropDirOf(node) : "", "drawio"),
        newFolder: (node) => naming.startCreate(node ? dropDirOf(node) : "", "folder"),
        upload: (node) => p.requestUpload(node ? dropDirOf(node) : ""),
        moveBib: (node) => node && movableBib(node) && (p.movingBib.value = node.file),
        rename: (node) => node && mutable(node) && naming.startRename(node),
        delete: (node) => node && mutable(node) && (p.deleting.value = node.file),
    };
    return {
        activePath: p.activePath, canEdit: session.ctx.canEdit, mainPath: session.ctx.mainPath,
        pdfPath: computed(() => session.builds.shown.value?.main_path ?? null),
        focusPath: focus.focusPath, renamingPath: naming.renamingPath, creating: naming.creating,
        dragging: drag.dragging, dropDir: drag.dropDir,
        openMenu, setMenu, isOpen, setOpen, mutable, movableBib,
        taken: (node) => {
            const parent = dirName(node.path);
            const group = parent ? p.byPath.value.get(parent)?.children ?? [] : p.nodes.value;
            return group.filter((n) => n.path !== node.path).map((n) => n.name);
        },
        press: (node) => {
            focus.focusPath.value = node.path;
            if (node.isFolder) setOpen(node, !isOpen(node));
            else if (node.file) session.ctx.openFile(node.file.id);
        },
        act: (action, node) => actions[action](node),
        rename: naming.endRename,
        create: naming.endCreate,
        dragOver: drag.dragOver,
        drop: drag.drop,
    };
}
