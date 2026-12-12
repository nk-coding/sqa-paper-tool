/**
 * Adding papers to a project: an identifier (DOI / arXiv id / URL) or a title,
 * or PDF files. Before anything is added the reuse lookup runs; when the paper
 * is already in the house the user decides between linking the existing PDF +
 * analysis ("Use it") and adding anyway (`ReusePrompt` shows {@link AddPaper.prompt}).
 */
import { ref, shallowRef } from "vue";
import { useI18n } from "vue-i18n";
import { errorText } from "@/lib/api";
import { paperTitle } from "@/lib/paper";
import { identifierLike, sha256Hex, type RelatedApi } from "@/lib/relatedApi";
import type { AddedPaper, PaperLookup, ProjectPaper } from "@/types";

export type ReuseChoice = "reuse" | "anyway" | "cancel";

export interface ReusePromptState {
    paper: NonNullable<PaperLookup["paper"]>;
    /** What was entered or dropped (identifier, title or file name). */
    input: string;
}

/** Is the looked-up paper one this project already holds? */
function inProject(found: NonNullable<PaperLookup["paper"]>, papers: ProjectPaper[]): ProjectPaper | null {
    const norm = (s: string | null | undefined) => (s ?? "").trim().toLowerCase();
    return papers.find((p) =>
        (!!found.doi && norm(p.doi) === norm(found.doi))
        || (!!found.arxiv_id && norm(p.arxiv_id) === norm(found.arxiv_id))
        || (!!found.title && norm(p.title) === norm(found.title)),
    ) ?? null;
}

export function useAddPaper(opts: {
    api: () => RelatedApi | null;
    papers: () => ProjectPaper[];
    added: (p: AddedPaper) => void;
}) {
    const { t } = useI18n();
    const busy = ref(false);
    const notice = ref<string | null>(null);
    const error = ref<string | null>(null);
    const prompt = shallowRef<ReusePromptState | null>(null);
    let answer: ((c: ReuseChoice) => void) | null = null;

    function ask(state: ReusePromptState): Promise<ReuseChoice> {
        prompt.value = state;
        return new Promise((resolve) => (answer = resolve));
    }
    function choose(c: ReuseChoice): void {
        prompt.value = null;
        answer?.(c);
        answer = null;
    }

    /** Lookup → (prompt) → decision; `null` = stop (cancelled or already here). */
    async function decide(lookup: PaperLookup, input: string): Promise<boolean | null> {
        if (!lookup.exists || !lookup.paper) return false;
        const here = inProject(lookup.paper, opts.papers());
        if (lookup.in_project || here) {
            notice.value = t("library.add.already", { title: here ? paperTitle(here) : lookup.paper.title || input });
            return null;
        }
        const c = await ask({ paper: lookup.paper, input });
        if (c === "cancel") notice.value = null;
        return c === "cancel" ? null : c === "reuse";
    }

    function report(res: AddedPaper): void {
        opts.added(res);
        const title = paperTitle(res.paper);
        notice.value = t(res.already ? "library.add.already" : res.reused ? "library.add.reused" : "library.add.added", { title });
    }

    async function addText(text: string): Promise<boolean> {
        const api = opts.api();
        const s = text.trim();
        if (!api || !s || busy.value) return false;
        busy.value = true;
        error.value = null;
        notice.value = t("library.add.checking");
        try {
            // The lookup matches titles too (title alias); adding a title searches the metadata services.
            if ((await decide(await api.lookup({ identifier: s }), s)) === null) return false;
            notice.value = t("library.add.adding");
            report(await api.add(identifierLike(s) ? { identifier: s } : { title: s }));
            return true;
        } catch (err) {
            notice.value = null;
            error.value = t("library.add.failed", { detail: errorText(err) });
            return false;
        } finally {
            busy.value = false;
        }
    }

    async function addFile(api: RelatedApi, file: File): Promise<void> {
        const sha256 = await sha256Hex(file);
        const reuse = sha256 ? await decide(await api.lookup({ sha256 }), file.name) : false;
        if (reuse === null) return;
        if (reuse && sha256) return report(await api.add({ sha256 }));
        notice.value = t("library.add.uploading", { file: file.name });
        report(await api.upload(file));
    }

    async function addFiles(files: File[]): Promise<void> {
        const api = opts.api();
        if (!api || busy.value) return;
        busy.value = true;
        error.value = null;
        try {
            for (const file of files) {
                try {
                    await addFile(api, file);
                } catch (err) {
                    error.value = t("library.add.uploadFailed", { detail: errorText(err) });
                }
            }
        } finally {
            busy.value = false;
        }
    }

    return { busy, notice, error, prompt, choose, addText, addFiles };
}
