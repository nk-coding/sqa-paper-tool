/**
 * The draw.io embed protocol as this app speaks it (docs/develop/drawio.md): the frame's URL and
 * the messages both ways (`proto=json`, https://www.drawio.com/doc/faq/embed-mode). Pure, no DOM:
 * `frame.ts` posts and receives them.
 *
 * The web app is ours, served from `drawio/` under the app's own origin (infra/drawio/fetch.sh);
 * its PreConfig.js locks it down whatever the URL says, the parameters here only shape the UI.
 */

/** Where the web app is served, relative to the app's `<base href>`. */
export const DRAWIO_PATH = "drawio/index.html";

export interface FrameOptions {
    lang: string;
    dark: boolean;
}

/** The frame's URL: embed mode with JSON messages, no exit or save buttons (every change is saved). */
export function drawioUrl(base: string, opts: FrameOptions): string {
    const params = new URLSearchParams({
        embed: "1",
        proto: "json",
        configure: "1",
        spin: "1",
        ui: "simple",
        noExitBtn: "1",
        noSaveBtn: "1",
        saveAndExit: "0",
        libraries: "1",
        lang: opts.lang === "de" ? "de" : "en",
        dark: opts.dark ? "1" : "0",
    });
    return `${new URL(DRAWIO_PATH, base).href}?${params}`;
}

/**
 * The editor's configuration (the answer to its `configure` event): uncompressed XML (diffable,
 * agents can edit it) and only fonts every browser and the PDF export have.
 */
export const DRAWIO_CONFIG = {
    compressXml: false,
    defaultFonts: ["Helvetica", "Times New Roman", "Courier New"],
};

/** What the frame tells us. */
export type DrawioEvent =
    | { event: "configure" }
    | { event: "init" }
    | { event: "load" }
    | { event: "autosave" | "save"; xml: string }
    | { event: "export"; format: string; data: string }
    | { event: "merge"; error?: string }
    | { event: "exit" };

const KNOWN = new Set(["configure", "init", "load", "autosave", "save", "export", "merge", "exit"]);

/** A message from the frame, or null for anything else (other frames, extensions, malformed data). */
export function parseDrawioMessage(data: unknown): DrawioEvent | null {
    if (typeof data !== "string") return null;
    let msg: unknown;
    try {
        msg = JSON.parse(data);
    } catch {
        return null;
    }
    if (!msg || typeof msg !== "object") return null;
    const m = msg as Record<string, unknown>;
    if (typeof m.event !== "string" || !KNOWN.has(m.event)) return null;
    if ((m.event === "autosave" || m.event === "save") && typeof m.xml !== "string") return null;
    if (m.event === "export" && typeof m.data !== "string") return null;
    if (m.event === "merge" && m.error != null) return { event: "merge", error: String(m.error) };
    return m as DrawioEvent;
}

/** What we tell the frame. */
export type DrawioAction =
    | { action: "configure"; config: typeof DRAWIO_CONFIG }
    | { action: "load"; xml: string; autosave: 1; readOnly: boolean; dark: boolean; title?: string }
    | { action: "merge"; xml: string }
    | { action: "export"; format: "svg"; theme: "light"; background: "none"; border: number; scale: 1; shadow: false; embedImages: true };

/** The export request for a paper figure: SVG cropped to the drawing plus a small border, light, transparent. */
export const EXPORT_SVG: Extract<DrawioAction, { action: "export" }> = {
    action: "export", format: "svg", theme: "light", background: "none", border: 4, scale: 1, shadow: false, embedImages: true,
};

/** The SVG text of an export's `data` (a data URI, base64 or not, or the text itself). */
export function svgOfExport(data: string): string {
    const m = /^data:image\/svg\+xml(;base64)?,/.exec(data);
    if (!m) return data;
    const payload = data.slice(m[0].length);
    if (!m[1]) return decodeURIComponent(payload);
    const bytes = Uint8Array.from(atob(payload), (c) => c.charCodeAt(0));
    return new TextDecoder().decode(bytes);
}
