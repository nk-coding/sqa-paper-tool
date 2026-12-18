// Guard (docs/develop/pdf-window.md): two editor tabs of a project and its PDF window on one channel.
// Opening the window detaches the PDF in every tab; the window shows the mark of the tab focused last
// and sends a double-click or a selection draft to that tab only; "show here again" closes the window
// and gives the PDF back to every tab, at the page the reader was on.
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PdfMark } from "@/components/pdf/mark";
import type { PdfSelection } from "@/components/pdf/selection";
import type { PdfChannel, PdfWindowMessage } from "@/lib/writing/pdfWindow";
import { PdfWindowEditor, type PdfWindowHandlers } from "./pdfWindowEditor";
import { PdfWindowLink } from "./pdfWindowLink";

/** One BroadcastChannel name: every page gets its messages except its own (as the browser does). */
function bus() {
    const subs = new Set<(m: PdfWindowMessage) => void>();
    return (): PdfChannel => {
        let mine: ((m: PdfWindowMessage) => void) | null = null;
        return {
            post: (m) => [...subs].filter((f) => f !== mine).forEach((f) => f(JSON.parse(JSON.stringify(m)))),
            listen: (fn) => void subs.add((mine = fn)),
            close: () => mine && subs.delete(mine),
        };
    };
}

const MARK: PdfMark = { pages: [{ page: 2, rects: [[1, 2, 3, 4]] }], segments: [], tone: "thread", nonce: 7 };
const SELECTION: PdfSelection = { text: "words", from: 1, to: 1, start: { page: 1, x: 1, y: 1 }, end: null };

function handlers() {
    return {
        kinds: () => ["comment", "claim"],
        inverse: vi.fn<PdfWindowHandlers["inverse"]>(),
        draft: vi.fn<PdfWindowHandlers["draft"]>(),
    } satisfies PdfWindowHandlers;
}

/** Every page a test opened, disposed after it (their heartbeat timers). */
const pages: { dispose(): void }[] = [];

function setup() {
    let clock = 1000;
    const now = () => clock;
    const channel = bus();
    const fakeWindow = { closed: false, focus: vi.fn() } as unknown as Window;
    const tabs = { a: new EventTarget(), b: new EventTarget() };
    const editor = (n: "a" | "b") => new PdfWindowEditor({
        projectId: "p", url: (from) => `/p/p/pdf?from=${from}`, target: () => "main.tex", channel: channel(), now,
        openWindow: () => fakeWindow, focusTarget: tabs[n],
    });
    const a = editor("a");
    const b = editor("b");
    pages.push(a, b);
    const ha = handlers();
    const hb = handlers();
    a.serve(ha);
    b.serve(hb);
    let page = 5;
    const reveal = vi.fn();
    const openWindow = () => {
        const w = new PdfWindowLink({ projectId: "p", openerId: null, page: () => page, onReveal: reveal, onNotice: vi.fn(), channel: channel(), now });
        pages.push(w);
        return w;
    };
    /** Focus one tab (a moment after everything before). */
    const focus = (n: "a" | "b") => {
        clock += 10;
        tabs[n].dispatchEvent(new Event("focus"));
    };
    return { a, b, ha, hb, openWindow, reveal, focus, setPage: (p: number) => (page = p) };
}

afterEach(() => {
    pages.splice(0).forEach((p) => p.dispose());
    vi.restoreAllMocks();
});

describe("two editor tabs and a PDF window", () => {
    it("detach the PDF in every tab while the window is open", () => {
        const { a, b, openWindow } = setup();
        expect(a.open()).toBe(true);
        expect(a.detached.value).toBe(true); // at once, before the window says hello
        expect(b.detached.value).toBe(false);
        openWindow();
        expect(a.detached.value && b.detached.value).toBe(true);
    });

    it("send the window's requests to the tab focused last, never to the other", () => {
        const { a, b, ha, hb, openWindow, focus } = setup();
        const win = openWindow();
        a.sendMark(3, MARK);
        focus("b");
        expect(win.inverse({ page: 1, x: 2, y: 3 }, "be", "fore")).toBe(true);
        expect(win.draft("comment", SELECTION)).toBe(true);
        expect(hb.inverse).toHaveBeenCalledWith({ page: 1, x: 2, y: 3 }, "be", "fore");
        expect(hb.draft).toHaveBeenCalledWith("comment", SELECTION);
        expect(ha.inverse).not.toHaveBeenCalled();
        expect(ha.draft).not.toHaveBeenCalled();
        expect(win.kinds.value).toEqual(["comment", "claim"]);
        expect(a.detached.value && b.detached.value).toBe(true);
    });

    it("follow focus: the mark and the requests move to the tab focused now", () => {
        const { a, b, ha, hb, openWindow, focus } = setup();
        const win = openWindow();
        a.sendMark(3, MARK);
        b.sendMark(3, { ...MARK, nonce: 8 });
        focus("a");
        expect(win.markFor(3)?.nonce).toBe(7);
        win.inverse({ page: 1, x: 2, y: 3 }, "", "");
        expect(ha.inverse).toHaveBeenCalledTimes(1);
        focus("b");
        expect(win.markFor(3)?.nonce).toBe(8);
        expect(win.markFor(4)).toBeNull();
        win.draft("claim", SELECTION);
        expect(hb.draft).toHaveBeenCalledWith("claim", SELECTION);
        expect(ha.draft).not.toHaveBeenCalled();
    });

    it("forward a forward search's box from the active tab only", () => {
        const { a, b, openWindow, reveal, focus } = setup();
        openWindow();
        focus("a");
        b.reveal({ page: 9, rects: [] });
        expect(reveal).not.toHaveBeenCalled();
        a.reveal({ page: 4, rects: [[0, 0, 1, 1]] });
        expect(reveal).toHaveBeenCalledWith({ page: 4, rects: [[0, 0, 1, 1]] });
    });

    it("close the window on 'show here again' and give the PDF back to every tab at the reader's page", () => {
        const { a, b, openWindow, setPage } = setup();
        const close = vi.spyOn(window, "close").mockImplementation(() => undefined);
        const win = openWindow();
        setPage(12);
        win.hello(); // the window's page changed
        a.reattach();
        expect(close).toHaveBeenCalled();
        win.dispose(); // the closing window's pagehide
        expect(a.detached.value || b.detached.value).toBe(false);
        expect(b.takeLastPage()).toBe(12);
        expect(b.takeLastPage()).toBeNull();
    });

    it("give the PDF back at once when the window asks to be shown in the editor again", () => {
        const { a, b, openWindow } = setup();
        vi.spyOn(window, "close").mockImplementation(() => undefined);
        const win = openWindow();
        win.reattach();
        expect(a.detached.value || b.detached.value).toBe(false);
    });
});

