/**
 * The settings a diagram is rendered and edited with before the page sends its own (adapted from
 * note's `plugin-hylimo`, MIT). Shared by the worker and the page so both mean the same "default".
 */
import type { DiagramConfig } from "@hylimo/diagram-common";
import type { EditorConfig, SharedSettings } from "@hylimo/diagram-protocol";

/** The interpreter's step budget for one render, HyLiMo's own: a runaway script fails, not hangs. */
export const MAX_EXECUTION_STEPS = 1_000_000;

/** Our request to a worker: `{ source }` → `PdfResult` (`render.ts`). */
export const RENDER_PDF = "sqa/renderPdf";

/** How far a graphical edit rounds the numbers it writes into the source (HyLiMo's defaults). */
export const defaultSharedSettings: SharedSettings = {
    translationPrecision: 1,
    resizePrecision: 1,
    linePointPosPrecision: 0.001,
    linePointDistancePrecision: 0.1,
    axisAlignedPosPrecision: 0.001,
    rotationPrecision: 1,
};

export const defaultEditorConfig: EditorConfig = { toolboxEnabled: true, snappingEnabled: true, gridEnabled: true };

/** External fonts stay off: a font URL in a diagram would be a request leaving the house. */
export function defaultDiagramConfig(theme: "light" | "dark"): DiagramConfig {
    return {
        theme,
        primaryColor: theme === "dark" ? "#ffffff" : "#000000",
        backgroundColor: theme === "dark" ? "#1e1e1e" : "#ffffff",
        enableFontSubsetting: true,
        enableExternalFonts: false,
    };
}
