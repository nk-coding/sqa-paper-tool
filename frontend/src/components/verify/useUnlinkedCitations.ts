/**
 * The Claims area's "Citations without claim" (docs/guide/verifying-claims.md): every `\cite` site of
 * the manuscript that no claim covers yet (GET /claims/scan), in file/line order. It only lists: a claim
 * is made when someone asks for one (`create`: a citation claim on the site's sentence, live anchors
 * when the file is open). Reloaded, a moment later, when claims or files change.
 */
import { computed, onMounted, ref } from "vue";
import { useDebounceFn } from "@vueuse/core";
import type { useAnnotations } from "@/components/editor/annotations/useAnnotations";
import { relRange } from "@/components/editor/annotations/editor/rel";
import { scanToClaimBody, unlinkedSites } from "@/lib/annotations/scan";
import type { Claim, ScanSite } from "@/lib/annotations/types";

type Annotations = ReturnType<typeof useAnnotations>;

export const siteKey = (s: Pick<ScanSite, "file_id" | "start">) => `site:${s.file_id}:${s.start}`;

export function useUnlinkedCitations(a: Annotations) {
    const sites = ref<ScanSite[]>([]);
    const loaded = ref(false);
    const api = () => a.store.api().claims;

    async function load(): Promise<void> {
        const list = await a.run("scan", () => api().scan());
        if (list) sites.value = list;
        loaded.value = true;
    }
    const later = useDebounceFn(load, 1000);
    onMounted(load);
    a.onEvents(["claims", "files"], () => void later());

    /** A citation claim on the site's sentence; the list is reloaded after it. */
    async function create(site: ScanSite): Promise<Claim | undefined> {
        const encode = (fileId: string, start: number, end: number) => {
            const r = relRange(a.ctx.getYText(fileId), fileId, start, end);
            return r.rel_start && r.rel_end ? { rel_start: r.rel_start, rel_end: r.rel_end } : null;
        };
        const { kind, ...range } = scanToClaimBody(site, encode);
        const made = await a.run(siteKey(site), () => api().create(range, kind));
        await load();
        return made;
    }

    return { unlinked: computed(() => unlinkedSites(sites.value)), loaded, load, create };
}
