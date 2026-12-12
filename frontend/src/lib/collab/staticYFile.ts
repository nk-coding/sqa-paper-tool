/**
 * Read-only stand-in for {@link openYFile}: a local Y.Doc filled once from text loaded over
 * REST, without a websocket. Used where the live document must not reach the browser, e.g.
 * the generated `sqa-refs.bib` for guests (the server refuses them the live room because it
 * holds confidential papers; the raw route serves them a filtered copy).
 */
import * as Y from "yjs";
import { Awareness } from "y-protocols/awareness";

export interface StaticYFile {
    doc: Y.Doc;
    ytext: Y.Text;
    awareness: Awareness;
    synced: Promise<void>;
    destroy(): void;
}

export function staticYFile(load: () => Promise<string>): StaticYFile {
    const doc = new Y.Doc();
    const ytext = doc.getText("content");
    const awareness = new Awareness(doc);
    awareness.setLocalState(null);
    const synced = load().then((text) => {
        ytext.insert(0, text);
    });
    synced.catch(() => undefined);
    return {
        doc, ytext, awareness, synced,
        destroy() {
            awareness.destroy();
            doc.destroy();
        },
    };
}
