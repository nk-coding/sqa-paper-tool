/**
 * Start re-attaching an annotation from a view outside the editor (the Verify mode): switch to the
 * editor, open the file there and wait for the new passage (docs/develop/claim-verification.md).
 *
 * The view's hold on the annotations store ends when it unmounts; if the editor had not attached yet,
 * the store would reset and forget the re-attach. This hold keeps it until the file's editor has
 * placed its annotations (or `timeoutMs` passed).
 */
import { watch, type WatchStopHandle } from "vue";
import type { AttachSource, useAnnotationsStore } from "@/lib/annotations/store";

type Store = ReturnType<typeof useAnnotationsStore>;

export async function reattachInEditor(
    store: Store, src: AttachSource, fileId: string, goToEditor: () => Promise<unknown>, start: () => void,
    timeoutMs = 60_000,
): Promise<void> {
    const release = store.attach(src);
    try {
        await goToEditor();
        start();
    } catch (err) {
        release();
        throw err;
    }
    let stop: WatchStopHandle | null = null;
    const finish = () => {
        stop?.();
        clearTimeout(timer);
        release();
    };
    const timer = setTimeout(finish, timeoutMs);
    if (store.placedIn(fileId)) return finish();
    stop = watch(() => store.placedIn(fileId), (placed) => void (placed && finish()));
}
