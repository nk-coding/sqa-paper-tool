import { afterEach, describe, expect, it, vi } from "vitest";
import { DrawioFrame } from "./frame";
import { drawioUrl, EXPORT_SVG, parseDrawioMessage, svgOfExport } from "./protocol";

const ORIGIN = "https://papers.example";

function setup() {
    const posted: unknown[] = [];
    const win = { postMessage: (data: string, origin: string) => posted.push({ ...JSON.parse(data), to: origin }) } as unknown as Window;
    const handlers = { ready: vi.fn(), loaded: vi.fn(), changed: vi.fn(), mergeFailed: vi.fn() };
    const frame = new DrawioFrame(() => win, handlers, ORIGIN);
    const send = (msg: object, from: unknown = win, origin = ORIGIN) => frame.receive(from, origin, JSON.stringify(msg));
    return { posted, win, handlers, frame, send };
}

/**
 * The draw.io embed protocol (docs/develop/drawio.md): the frame is configured, loaded and asked for
 * exports by JSON messages, and only its own window on our own origin is listened to.
 */
describe("draw.io frame messages", () => {
    let dispose: (() => void) | null = null;
    afterEach(() => dispose?.());

    it("answers configure, reports ready, loads, saves and merge errors", () => {
        const { posted, handlers, frame, send } = setup();
        dispose = () => frame.dispose();
        send({ event: "configure" });
        expect(posted).toEqual([{ action: "configure", config: { compressXml: false, defaultFonts: ["Helvetica", "Times New Roman", "Courier New"] }, to: ORIGIN }]);
        send({ event: "init" });
        expect(handlers.ready).toHaveBeenCalledOnce();
        frame.load("<mxfile/>", { readOnly: false, dark: true });
        expect(posted.at(-1)).toEqual({ action: "load", xml: "<mxfile/>", autosave: 1, readOnly: false, dark: true, to: ORIGIN });
        send({ event: "load" });
        send({ event: "autosave", xml: "<mxfile a/>" });
        send({ event: "save", xml: "<mxfile b/>" });
        send({ event: "merge", error: "bad xml" });
        expect(handlers.loaded).toHaveBeenCalledOnce();
        expect(handlers.changed.mock.calls).toEqual([["<mxfile a/>", "autosave"], ["<mxfile b/>", "save"]]);
        expect(handlers.mergeFailed).toHaveBeenCalledWith("bad xml");
    });

    it("ignores other windows, other origins and anything that is not a draw.io event", () => {
        const { handlers, frame, send } = setup();
        dispose = () => frame.dispose();
        send({ event: "autosave", xml: "x" }, {});
        send({ event: "autosave", xml: "x" }, undefined, "https://evil.example");
        frame.receive(undefined, ORIGIN, "not json");
        expect(handlers.changed).not.toHaveBeenCalled();
        expect(parseDrawioMessage(JSON.stringify({ event: "autosave" }))).toBeNull();
        expect(parseDrawioMessage(JSON.stringify({ event: "unknown" }))).toBeNull();
        expect(parseDrawioMessage({ event: "init" })).toBeNull();
    });

    it("turns an export request into the SVG of the answer, in order", async () => {
        const { posted, frame, send } = setup();
        dispose = () => frame.dispose();
        const first = frame.exportSvg();
        const second = frame.exportSvg();
        expect(posted).toEqual([{ ...EXPORT_SVG, to: ORIGIN }, { ...EXPORT_SVG, to: ORIGIN }]);
        send({ event: "export", format: "svg", data: `data:image/svg+xml;base64,${btoa("<svg>1</svg>")}` });
        send({ event: "export", format: "svg", data: "<svg>2</svg>" });
        await expect(first).resolves.toBe("<svg>1</svg>");
        await expect(second).resolves.toBe("<svg>2</svg>");
        const pending = frame.exportSvg();
        frame.dispose();
        await expect(pending).rejects.toThrow("closed");
    });

    it("opens our own web app in embed mode with JSON messages", () => {
        const url = new URL(drawioUrl("https://papers.example/paper/", { lang: "de", dark: false }));
        expect(url.origin + url.pathname).toBe("https://papers.example/paper/drawio/index.html");
        expect(Object.fromEntries(url.searchParams)).toMatchObject({ embed: "1", proto: "json", configure: "1", lang: "de", dark: "0", noExitBtn: "1" });
        expect(svgOfExport("data:image/svg+xml,%3Csvg%2F%3E")).toBe("<svg/>");
    });
});
