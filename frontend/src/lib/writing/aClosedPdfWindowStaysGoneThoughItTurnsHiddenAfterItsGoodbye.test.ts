// Guard (docs/develop/pdf-window.md): closing the PDF window gives the PDF back to the editor tab
// within the goodbye grace. A closing page fires `visibilitychange` (hidden) after `pagehide`; a
// hello then counted the window as a hidden one for ALIVE_HIDDEN_MS, and the pane stayed away for
// over a minute. After its goodbye a page stays silent, unless the back/forward cache restores it.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PdfWindowLink } from "@/components/editor/pdf/pdfWindowLink";
import { GOODBYE_GRACE_MS, HEARTBEAT_MS, WindowsSeen, type PdfChannel, type PdfWindowMessage } from "./pdfWindow";

function recordingChannel(sent: PdfWindowMessage[]): PdfChannel {
    return { post: (m) => sent.push(m), listen: () => {}, close: () => {} };
}

function setHidden(hidden: boolean): void {
    Object.defineProperty(document, "hidden", { configurable: true, get: () => hidden });
    document.dispatchEvent(new Event("visibilitychange"));
}

describe("closing the PDF window", () => {
    let sent: PdfWindowMessage[];
    let link: PdfWindowLink;

    beforeEach(() => {
        vi.useFakeTimers();
        sent = [];
        link = new PdfWindowLink({
            projectId: "p", openerId: null, page: () => 3, onReveal: () => {}, onNotice: () => {}, channel: recordingChannel(sent),
        });
    });

    afterEach(() => {
        link.dispose();
        setHidden(false);
        vi.useRealTimers();
    });

    it("says nothing after its goodbye, so the editor tab takes the PDF back after the grace", () => {
        window.dispatchEvent(new Event("pagehide"));
        setHidden(true);
        vi.advanceTimersByTime(HEARTBEAT_MS * 2);
        link.hello();

        const afterBye = sent.slice(sent.findIndex((m) => m.type === "window-gone") + 1);
        expect(afterBye.filter((m) => m.type === "window")).toEqual([]);

        const seen = new WindowsSeen();
        sent.forEach((m) => seen.receive(m, 0));
        expect(seen.open(GOODBYE_GRACE_MS)).toBe(false);
        expect(seen.lastPage).toBe(3);
    });

    it("speaks again when the back/forward cache restores it", () => {
        window.dispatchEvent(new Event("pagehide"));
        sent.length = 0;
        window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
        expect(sent.map((m) => m.type)).toEqual(["window"]);
    });

    it("says goodbye only once, also when it is disposed after the page was hidden", () => {
        window.dispatchEvent(new Event("pagehide"));
        link.dispose();
        expect(sent.filter((m) => m.type === "window-gone")).toHaveLength(1);
    });
});
