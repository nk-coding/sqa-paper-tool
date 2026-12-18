/**
 * HyLiMo's sprotty canvas and the colours it is drawn with (adapted from note's `plugin-hylimo`,
 * MIT; note also patches sprotty for shadow roots, which this app does not use).
 */
import {
    RemoteRedoAction, RemoteUndoAction, TransactionalAction, type DynamicLanguageServerConfig, type EditorConfig,
} from "@hylimo/diagram-protocol";
import { createContainer, TYPES } from "@hylimo/diagram-ui";
import type { Container } from "inversify";
import type { Action } from "sprotty-protocol";
import { cssColorToHex } from "../monaco/theme";
import { defaultDiagramConfig, defaultEditorConfig, defaultSharedSettings } from "./defaults";

let instances = 0;

/**
 * A container for one canvas and the id its placeholder element carries. Read-only (viewers,
 * commenters, guests): sprotty's locker refuses the actions that write (a drag, undo, redo), so
 * panning, zooming and selecting still work and nothing springs back after a refused write.
 */
export function createCanvas(readOnly: boolean): { container: Container; widgetId: string } {
    const widgetId = `hylimo-canvas-${instances++}`;
    const container = createContainer(widgetId);
    if (readOnly) {
        const blocked = new Set<string>([TransactionalAction.KIND, RemoteUndoAction.KIND, RemoteRedoAction.KIND]);
        container.rebind(TYPES.IDiagramLocker).toConstantValue({ isAllowed: (action: Action) => !blocked.has(action.kind) });
    }
    return { container, widgetId };
}

/** Whether an element takes room on screen: a hidden pane (`display: none`) or a collapsed one has none. */
export function hasSize(el: Element): boolean {
    const { width, height } = el.getBoundingClientRect();
    return width > 0 && height > 0;
}

function isDark(): boolean {
    return document.documentElement.classList.contains("dark");
}

function token(name: string, fallback: string): string {
    return cssColorToHex(getComputedStyle(document.documentElement).getPropertyValue(name)) ?? fallback;
}

/**
 * The servers' config for the app's current theme: strokes in `--foreground` on `--background`, as
 * `#rrggbb` (the interpreter, fonts and PDF all take hex, not the app's oklch). The exported PDF
 * does not use this: it is always black on white (`render.ts`).
 */
export function themedConfig(editorConfig: EditorConfig = defaultEditorConfig): DynamicLanguageServerConfig {
    const dark = isDark();
    const base = defaultDiagramConfig(dark ? "dark" : "light");
    return {
        diagramConfig: { ...base, primaryColor: token("--foreground", base.primaryColor), backgroundColor: token("--background", base.backgroundColor) },
        settings: defaultSharedSettings,
        editorConfig,
    };
}

/** Calls `fn` whenever the app switches between light and dark; returns the stop. */
export function onThemeChange(fn: () => void): () => void {
    let last = isDark();
    const observer = new MutationObserver(() => {
        if (isDark() === last) return;
        last = isDark();
        fn();
    });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
}
