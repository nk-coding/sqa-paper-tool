/**
 * Paste or drop an image into a LaTeX file: the image is uploaded to `figures/<name>` (a free
 * name; GIF/WebP/SVG/BMP become PNG so pdfLaTeX can include them) and a figure environment is
 * inserted where the cursor (or the drop) was — tracked by a decoration while the upload runs.
 * Editors only. A small overlay at the bottom of the editor reports the upload.
 */
import type * as Monaco from "monaco-editor";

import type { EditorContext } from "@/components/editor/context";
import type { ContributionArgs } from "@/components/editor/monaco/types";
import { i18n } from "@/i18n";
import { projectApi } from "@/lib/writing/api";

import { docFor } from "./docs";

const t = (key: string, named: Record<string, unknown> = {}) => i18n.global.t(`latex.${key}`, named);

export const FIGURE_DIR = "figures";
const KEEP_TYPES: Record<string, string> = { "image/png": "png", "image/jpeg": "jpg", "application/pdf": "pdf" };
const GENERIC = /^(image|images|img|clipboard|pasted|unnamed|untitled|bild|blob|download)?$/;

// ---------------------------------------------------------------------------- names and snippet (pure)

/** File stem for a figure: lowercase ASCII, digits, `-`; generic names become "figure". */
export function figureStem(fileName: string): string {
    const stem = fileName.replace(/\.[^.]*$/, "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase()
        .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
    return GENERIC.test(stem) ? "figure" : stem;
}

/** Extension the uploaded file will have (images other than PNG/JPEG/PDF are converted to PNG). */
export const figureExtension = (mime: string): string => KEEP_TYPES[mime] ?? "png";

/** A project path `figures/<stem>.<ext>` not yet taken (case-insensitive): `-2`, `-3`, … on clashes. */
export function figurePath(fileName: string, mime: string, taken: Iterable<string>): string {
    const used = new Set([...taken].map((p) => p.toLowerCase()));
    const stem = figureStem(fileName);
    const ext = figureExtension(mime);
    for (let n = 1; ; n++) {
        const path = `${FIGURE_DIR}/${stem}${n === 1 ? "" : `-${n}`}.${ext}`;
        if (!used.has(path.toLowerCase())) return path;
    }
}

/** The figure environment for `path`; `caret` is the offset inside `\caption{}`. */
export function figureSnippet(path: string, indent = "", unit = "  "): { text: string; caret: number } {
    const label = `fig:${path.replace(/^.*\//, "").replace(/\.[^.]*$/, "")}`;
    const head = [`\\begin{figure}[htbp]`, `${unit}\\centering`, `${unit}\\includegraphics[width=\\linewidth]{${path}}`, `${unit}\\caption{`]
        .map((l, i) => (i ? indent + l : l)).join("\n");
    const tail = `}\n${indent}${unit}\\label{${label}}\n${indent}\\end{figure}`;
    return { text: head + tail, caret: head.length };
}

/** Snippet placed on lines of its own at `pos` of a line with text `line` starting at `lineFrom`. */
export function figureInsertion(
    path: string, line: string, lineFrom: number, pos: number, unit = "  ",
): { from: number; insert: string; caret: number } {
    const indent = /^\s*/.exec(line)![0];
    const before = line.slice(0, pos - lineFrom);
    const after = line.slice(pos - lineFrom);
    const lead = before.trim() ? `\n${indent}` : "";
    const trail = after.trim() ? `\n${indent}` : "";
    const { text, caret } = figureSnippet(path, indent, unit);
    return { from: pos, insert: lead + text + trail, caret: lead.length + caret };
}

// ---------------------------------------------------------------------------- files

const isFigureFile = (f: File) => f.type.startsWith("image/") || f.type === "application/pdf";

/** Draw an image the TeX engines cannot include into a PNG. */
async function rasterise(file: File): Promise<Blob> {
    const url = URL.createObjectURL(file);
    try {
        const img = new Image();
        img.src = url;
        await img.decode();
        const canvas = document.createElement("canvas");
        canvas.width = img.naturalWidth || 800;
        canvas.height = img.naturalHeight || 600;
        canvas.getContext("2d")!.drawImage(img, 0, 0, canvas.width, canvas.height);
        return await new Promise<Blob>((resolve, reject) =>
            canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("PNG conversion failed"))), "image/png"));
    } finally {
        URL.revokeObjectURL(url);
    }
}

async function uploadable(file: File, path: string): Promise<File> {
    if (KEEP_TYPES[file.type]) return file;
    return new File([await rasterise(file)], path.replace(/^.*\//, ""), { type: "image/png" });
}

// ---------------------------------------------------------------------------- status overlay

/** A one-line status at the bottom right of the editor (`id`: one widget per purpose and editor). */
export function statusWidget(editor: Monaco.editor.IStandaloneCodeEditor, id = "sqa.latex.uploadStatus") {
    const dom = document.createElement("div");
    dom.className = "lx-upload";
    dom.setAttribute("role", "status");
    let timer: ReturnType<typeof setTimeout> | null = null;
    let shown = false;
    const widget: Monaco.editor.IOverlayWidget = {
        getId: () => id,
        getDomNode: () => dom,
        getPosition: () => ({ preference: 1 /* OverlayWidgetPositionPreference.BOTTOM_RIGHT_CORNER */ }),
    };
    const hide = () => {
        if (shown) editor.removeOverlayWidget(widget);
        shown = false;
    };
    return {
        show(text: string, error = false, ms = 0) {
            if (timer) clearTimeout(timer);
            dom.textContent = text;
            dom.classList.toggle("lx-upload-error", error);
            if (!shown) editor.addOverlayWidget(widget);
            shown = true;
            if (ms) timer = setTimeout(hide, ms);
        },
        dispose() {
            if (timer) clearTimeout(timer);
            hide();
        },
    };
}

// ---------------------------------------------------------------------------- upload + insert

const reserved = new Set<string>(); // paths of uploads still in flight (two quick pastes get two names)

interface Host {
    editor: Monaco.editor.IStandaloneCodeEditor;
    model: Monaco.editor.ITextModel;
    ctx: EditorContext;
    status: ReturnType<typeof statusWidget>;
}

function insertFigure(h: Host, offset: number, path: string): void {
    // Never inside another float (e.g. the \caption{} the previous paste left the cursor in).
    const float = docFor(h.model)?.structure.floats.find((f) => offset > f.from && offset < f.to);
    const pos = h.model.getPositionAt(float ? float.to : offset);
    const lineFrom = h.model.getOffsetAt({ lineNumber: pos.lineNumber, column: 1 });
    const unit = " ".repeat(h.model.getOptions().indentSize);
    const ins = figureInsertion(path, h.model.getLineContent(pos.lineNumber), lineFrom, lineFrom + pos.column - 1, unit);
    const at = h.model.getPositionAt(ins.from);
    h.editor.executeEdits("latex.figure", [{ range: { startLineNumber: at.lineNumber, startColumn: at.column, endLineNumber: at.lineNumber, endColumn: at.column }, text: ins.insert }]);
    const caret = h.model.getPositionAt(ins.from + ins.caret);
    h.editor.setPosition(caret);
    h.editor.revealPositionInCenterIfOutsideViewport(caret);
}

async function uploadFigure(h: Host, file: File, at: Monaco.IPosition): Promise<void> {
    const path = figurePath(file.name, file.type, [...h.ctx.files.value.map((f) => f.path), ...reserved]);
    reserved.add(path);
    const marker = h.editor.createDecorationsCollection([{
        range: { startLineNumber: at.lineNumber, startColumn: at.column, endLineNumber: at.lineNumber, endColumn: at.column },
        options: { stickiness: 3 /* GrowsOnlyWhenTypingAfter: the start stays where the image was pasted */ },
    }]);
    h.status.show(t("figure.uploading", { path }));
    try {
        const api = projectApi(h.ctx.projectId, { shareToken: h.ctx.shareToken, guestName: h.ctx.guestName.value });
        await api.upload(await uploadable(file, path), path);
        const range = marker.getRange(0);
        if (range && !h.model.isDisposed()) insertFigure(h, h.model.getOffsetAt(range.getStartPosition()), path);
        h.status.show(t("figure.uploaded", { path }), false, 2500);
        void h.ctx.refreshFiles();
    } catch (err) {
        h.status.show(t("figure.failed", { detail: err instanceof Error ? err.message : String(err) }), true, 6000);
    } finally {
        marker.clear();
        reserved.delete(path);
    }
}

const canInsert = (args: ContributionArgs) => args.ctx.canEdit.value && !args.readOnly && !args.editor.getRawOptions().readOnly;

/** Paste/drop of images → upload to figures/ and insert a figure environment (capture phase, before Monaco). */
export function figureContribution(args: ContributionArgs): Monaco.IDisposable[] {
    const { editor, model, ctx } = args;
    const status = statusWidget(editor);
    const host: Host = { editor, model, ctx, status };
    const node = editor.getContainerDomNode();
    const onPaste = (event: ClipboardEvent) => {
        const data = event.clipboardData;
        // Office apps put a picture of copied text next to the text: text wins.
        if (!editor.hasTextFocus() || !data || data.getData("text/plain").trim() || !canInsert(args)) return;
        const files = [...data.files].filter(isFigureFile);
        if (!files.length) return;
        event.preventDefault();
        event.stopPropagation();
        const at = editor.getPosition();
        if (at) for (const f of files) void uploadFigure(host, f, at);
    };
    const onDrop = (event: DragEvent) => {
        const files = [...(event.dataTransfer?.files ?? [])].filter(isFigureFile);
        if (!files.length || !canInsert(args)) return;
        event.preventDefault();
        event.stopPropagation();
        const at = editor.getTargetAtClientPoint(event.clientX, event.clientY)?.position ?? editor.getPosition();
        if (at) for (const f of files) void uploadFigure(host, f, at);
    };
    node.addEventListener("paste", onPaste, true);
    node.addEventListener("drop", onDrop, true);
    return [{
        dispose() {
            node.removeEventListener("paste", onPaste, true);
            node.removeEventListener("drop", onDrop, true);
            status.dispose();
        },
    }];
}
