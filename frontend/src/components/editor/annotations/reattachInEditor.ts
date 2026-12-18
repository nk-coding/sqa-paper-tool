/**
 * Views outside the editor (Verify, Related work → Claims, the chat) that send the user to an item in
 * the editor (docs/develop/claim-verification.md).
 *
 * The view's hold on the annotations store ends when it unmounts; if the editor had not attached yet,
 * the store would reset and forget what was asked of it (the focused item, the re-attach). A hold
 * keeps the store until the file's editor has placed its annotations (or `timeoutMs` passed).
 */
import { watch, type WatchStopHandle } from "vue";
import type { AttachSource, useAnnotationsStore } from "@/lib/annotations/store";

type Store = ReturnType<typeof useAnnotationsStore>;

/** Keep the store attached until `fileId`'s annotations are placed in its editor; returns the release. */
export function holdUntilPlaced(store: Store, src: AttachSource, fileId: string, timeoutMs = 60_000): () => void {
    const release = store.attach(src);
    let stop: WatchStopHandle | null = null;
    const finish = () => {
        stop?.();
        clearTimeout(timer);
        release();
    };
    const timer = setTimeout(finish, timeoutMs);
    if (store.placedIn(fileId)) {
        // Placed already (the editor is open): released once the caller's own work has run.
        void Promise.resolve().then(finish);
        return finish;
    }
    stop = watch(() => store.placedIn(fileId), (placed) => void (placed && finish()));
    return finish;
}

/** Start re-attaching an annotation from a view outside the editor: switch to it, open the file, wait for the new passage. */
export async function reattachInEditor(
    store: Store, src: AttachSource, fileId: string, goToEditor: () => Promise<unknown>, start: () => void,
    timeoutMs = 60_000,
): Promise<void> {
    const hold = holdUntilPlaced(store, src, fileId, timeoutMs);
    try {
        await goToEditor();
        start();
    } catch (err) {
        hold();
        throw err;
    }
}
