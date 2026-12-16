/**
 * The text of any project file, for marking and placing review items in the PDF when their file is not
 * open (the PDF layout's rail shows the whole document, ADR 5): the open document's live text, else
 * the server's text of the file's current version, fetched once and kept per version. `textOf` is
 * reactive: it gives null until a fetched text arrives, then a computed or watcher that read it runs
 * again; `arrived` counts arrivals for watchers that list their sources.
 */
import { computed, shallowReactive } from "vue";

export interface DocumentTextSources {
    /** The live text of an open file, else null. */
    live(fileId: string): string | null;
    /** The file's current version (null: not a project file), the cache key with its id. */
    version(fileId: string): string | null;
    fetchText(fileId: string, version: string): Promise<string>;
}

export function useDocumentTexts(src: DocumentTextSources) {
    const texts = shallowReactive(new Map<string, string>());
    const asked = new Set<string>();

    function textOf(fileId: string): string | null {
        const live = src.live(fileId);
        if (live !== null) return live;
        const version = src.version(fileId);
        if (version === null) return null;
        const key = `${fileId}@${version}`;
        const known = texts.get(key);
        if (known !== undefined) return known;
        if (!asked.has(key)) {
            asked.add(key);
            src.fetchText(fileId, version).then((t) => keep(fileId, key, t), () => undefined);
        }
        return null;
    }

    /** Only the newest version of a file is kept. */
    let arrivals = 0;
    const count = shallowReactive({ n: 0 });
    function keep(fileId: string, key: string, text: string) {
        for (const k of [...texts.keys()]) if (k.startsWith(`${fileId}@`) && k !== key) texts.delete(k);
        texts.set(key, text);
        count.n = ++arrivals;
    }

    return { textOf, arrived: computed(() => count.n) };
}
