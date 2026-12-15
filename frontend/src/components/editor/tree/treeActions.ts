/**
 * What the file tree does to the project: create, upload, rename, move, delete. The tree's own
 * view state (open folders, focus, the row being named, the drag) lives in `useFileTree`.
 */
import { ref } from "vue";
import { ApiError, errorText } from "@/lib/api";
import { diagramFormatById } from "@/lib/diagrams/formats";
import { baseName, dirName, isInside, joinPath, isValidPath, movedPath } from "@/lib/writing/tree";
import type { EditorFile } from "@/lib/writing/types";
import type { EditorSession } from "../shell/session";
import type { Creating } from "./treeContext";

function isZip(f: File): boolean {
    return f.name.toLowerCase().endsWith(".zip");
}

export function createTreeActions(session: EditorSession) {
    const { api } = session;
    const error = ref<string | null>(null);
    const busy = ref(false);

    async function run(fn: () => Promise<unknown>): Promise<boolean> {
        busy.value = true;
        error.value = null;
        try {
            await fn();
            await session.refreshFiles();
            return true;
        } catch (err) {
            // "quota": the project's storage quota (files or bytes) is full; FileTree explains it.
            error.value = err instanceof ApiError && err.code === "quota_exceeded" ? "quota" : errorText(err);
            return false;
        } finally {
            busy.value = false;
        }
    }

    /** Write to `path` with `fn`, or refuse a path the server would refuse anyway. */
    function checked(path: string, fn: () => Promise<unknown>): Promise<boolean> {
        if (isValidPath(path)) return run(fn);
        error.value = "invalid";
        return Promise.resolve(false);
    }

    /** A new file, folder or diagram (`type` a diagram format's id: a text file that starts from its template). */
    async function create(type: Creating["type"], dir: string, name: string): Promise<boolean> {
        const format = diagramFormatById(type);
        const path = joinPath(dir, format ? format.newFile.name(name) : name.trim());
        const content = type === "folder" ? undefined : format ? format.newFile.template(path) : "";
        let created: EditorFile | null = null;
        const ok = await checked(path, async () => (created = await api.createFile(path, type === "folder" ? "folder" : "text", content)));
        const file = created as EditorFile | null;
        if (ok && file && file.kind !== "folder") session.ctx.openFile(file.id);
        return ok;
    }

    function rename(file: EditorFile, name: string): Promise<boolean> {
        const path = joinPath(dirName(file.path), name.trim());
        return path === file.path ? Promise.resolve(true) : checked(path, () => api.moveFile(file.id, path));
    }

    function move(file: EditorFile, targetDir: string): Promise<boolean> {
        const path = movedPath(file.path, targetDir);
        return path ? run(() => api.moveFile(file.id, path)) : Promise.resolve(false);
    }

    function remove(file: EditorFile): Promise<boolean> {
        const gone = session.files.value.filter((f) => isInside(f.path, file.path)).map((f) => f.id);
        for (const id of gone) session.tabs.close(id);
        return run(() => api.deleteFile(file.id));
    }

    /** Upload into `dir`; a .zip unpacks there (the server does it). */
    function upload(files: File[], dir: string): Promise<boolean> {
        return run(async () => {
            for (const f of files) await api.upload(f, isZip(f) ? dir : joinPath(dir, baseName(f.name)));
        });
    }

    return { error, busy, create, rename, move, remove, upload };
}

export type TreeActions = ReturnType<typeof createTreeActions>;
