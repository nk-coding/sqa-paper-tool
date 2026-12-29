/**
 * The app's end of the channel to an artefact's frame (artefactMarks.js in it): sends what to mark, gets
 * the element that was clicked. The frame's first message brings a MessagePort, sent by our script before
 * any script of the page runs; every later `message` of the frame is ignored, and what comes over the
 * port counts only when it names an element of the document (`artefactReply`).
 */
import { onBeforeUnmount, ref, watch, type Ref } from "vue";
import { useEventListener } from "@vueuse/core";
import { artefactReply, type ArtefactElement, type ArtefactMarks } from "@/lib/sources/artefact";

export function useArtefactMarks(o: {
    frame: Ref<HTMLIFrameElement | null>;
    elements: () => ArtefactElement[];
    marks: () => Omit<ArtefactMarks, "elements">;
    onPick: (key: string) => void;
}) {
    let port: MessagePort | null = null;
    /** The chosen element cannot be seen on the page (a script removed or hides it). */
    const hidden = ref<string | null>(null);

    function close(): void {
        port?.close();
        port = null;
        hidden.value = null;
    }
    // A new frame (another version, Reload) says hello again.
    watch(o.frame, close, { flush: "sync" });
    onBeforeUnmount(close);

    useEventListener(window, "message", (e: MessageEvent) => {
        const from = o.frame.value?.contentWindow;
        if (port || !from || e.source !== from || !e.ports[0]) return;
        port = e.ports[0];
        port.onmessage = ({ data }) => {
            const reply = artefactReply(data, o.elements());
            if (!reply) return;
            if ("pick" in reply) o.onPick(reply.pick);
            else hidden.value = reply.shown ? null : reply.chosen;
        };
        const elements = o.elements().map(({ key, tag, generated, text }) => ({ key, tag, generated, text }));
        port.postMessage({ ...o.marks(), elements } satisfies ArtefactMarks);
    });
    watch(o.marks, (marks) => port?.postMessage(marks satisfies ArtefactMarks));

    return { hidden };
}
