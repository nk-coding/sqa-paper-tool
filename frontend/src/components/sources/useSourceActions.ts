/**
 * What editors do with sources, shared by the Sources panel and the source view: upload files (a new
 * source each, or a new version of an upload), cite a project file, write a new note, add a link
 * (once the server resolves `web`), flip the confidential flag, remove. Each write updates the list
 * and reports its error in `error`; a new source opens in the main area.
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { errorText } from "@/lib/api";
import { confirmUnflag } from "@/lib/confidentialConfirm";
import { sourceFullName } from "@/lib/sources/evidence";
import type { SourceBrief } from "@/lib/sources/types";
import { useSources } from "./context";

export function useSourceActions() {
    const { t } = useI18n();
    const router = useRouter();
    const { ctx, store } = useSources();
    const busy = ref<string | null>(null);
    const error = ref<string | null>(null);
    const api = () => ctx.api.value!;

    async function run<T>(key: string, fn: () => Promise<T>): Promise<T | undefined> {
        busy.value = key;
        error.value = null;
        try {
            return await fn();
        } catch (err) {
            error.value = errorText(err);
            return undefined;
        } finally {
            busy.value = null;
        }
    }

    function opened(row: SourceBrief): void {
        store.upsert(row);
        void router.push(ctx.to(row.key));
    }

    async function upload(files: File[]): Promise<void> {
        if (!ctx.canEdit.value) return;
        let last: SourceBrief | undefined;
        for (const file of files) {
            const row = await run("upload", () => api().upload(file));
            if (row) store.upsert((last = row));
        }
        if (last) opened(last);
    }

    /** Fails loudly (the dialogs show the error). */
    const addProjectFile = async (path: string) => opened(await api().addProjectFile(path));
    const addLink = async (url: string) => opened(await api().addLink(url));
    const newNote = async (title: string) => opened(await api().createNote("", title));

    const newVersion = (s: SourceBrief, file: File) =>
        run(s.key, async () => store.upsert(await api().upload(file, s.key)));
    /** Un-flagging asks first (ADR 3 §3). */
    async function setConfidential(s: SourceBrief, value: boolean): Promise<void> {
        if (!value && s.confidential && !(await confirmUnflag("source", s.name))) return;
        await run(s.key, async () => store.upsert(await api().setConfidential(s.key, value, !value)));
    }

    async function remove(s: SourceBrief): Promise<boolean> {
        const cited = s.citations.claims;
        if (!window.confirm(t("sources.row.confirmRemove", { name: sourceFullName(s), n: cited }, cited))) return false;
        const done = await run(s.key, () => api().remove(s.key));
        if (!done) return false;
        store.drop(s.key);
        return true;
    }

    return { ctx, store, busy, error, upload, addProjectFile, addLink, newNote, newVersion, setConfidential, remove };
}
