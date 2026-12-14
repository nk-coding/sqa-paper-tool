/**
 * One open `.drawio` file's draw.io frame: the channel (`frame.ts`) on the iframe, the sync with the
 * file's live Y.Text (`sync.ts`; the Y.Text comes from the file's Monaco editor, the XML view, which
 * stays mounted for it), and what the export needs (`ExportableDiagram`). The editor follows the
 * app's theme and becomes read-only or writable with the person's rights.
 */
import { computed, onBeforeUnmount, ref, shallowRef, watch, type Ref } from "vue";
import type * as Monaco from "monaco-editor";
import type * as Y from "yjs";
import { useSettingsStore } from "@/stores/settings";
import type { ExportableDiagram } from "../diagrams/useDiagramExport";
import { applyThroughEditor } from "../diagrams/editorEdit";
import { useSession } from "../shell/inject";
import { DrawioFrame } from "./frame";
import { renderFramePdf } from "./render";
import { DrawioSync, parsesAsDiagram } from "./sync";

interface Bound {
    ytext: Y.Text;
    editor: Monaco.editor.IStandaloneCodeEditor;
}

export function useDrawioFrame(fileId: string, iframe: Ref<HTMLIFrameElement | null>, readOnly: Ref<boolean>) {
    const session = useSession();
    const settings = useSettingsStore();
    const bound = shallowRef<Bound | null>(null);
    /** The editor showed the file (after the first `load`). */
    const shown = ref(false);
    /** The file's text is no well-formed diagram XML right now. */
    const broken = ref(false);
    let sync: DrawioSync | null = null;
    let unmounted = false;

    const frame = new DrawioFrame(() => iframe.value?.contentWindow ?? null, {
        ready: () => void start(),
        loaded: () => (shown.value = true),
        changed: (xml) => sync?.saved(xml),
    });

    const loadOptions = () => ({ readOnly: readOnly.value, dark: settings.isDark });

    /** The frame waits for a diagram: once the text has its server content, load it. */
    async function start(): Promise<void> {
        const open = await session.registry.waitFor(fileId);
        await open.synced.catch(() => undefined);
        if (unmounted) return;
        sync?.dispose();
        sync = new DrawioSync(open.ytext, { load: (xml) => frame.load(xml, loadOptions()), merge: (xml) => frame.merge(xml) }, {
            readOnly: () => readOnly.value,
            parses: parsesAsDiagram,
            invalid: (b) => (broken.value = b),
        });
        sync.loadInto();
        bound.value = { ytext: open.ytext, editor: open.editor };
    }

    // Read-only and dark mode are options of `load`: shown again with the new ones.
    watch([readOnly, () => settings.isDark], () => shown.value && sync?.loadInto());

    const exportable = computed<ExportableDiagram | null>(() => {
        const b = bound.value;
        if (!b || !shown.value) return null;
        return {
            ytext: b.ytext,
            applyEdit: (edit, origin) => applyThroughEditor(b.editor, edit, origin),
            renderPdf: () => renderFramePdf(frame),
        };
    });

    onBeforeUnmount(() => {
        unmounted = true;
        sync?.dispose();
        frame.dispose();
    });

    return { exportable, shown, broken };
}
