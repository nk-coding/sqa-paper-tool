/**
 * Monaco themes made from the app's CSS tokens (oklch in index.css): Monaco only takes hex, so
 * every token is painted on a 1×1 canvas and read back. Two themes (`sqa-light`, `sqa-dark`) are
 * rebuilt and switched whenever the app's theme (`.dark` on <html>) changes.
 */
import type { MonacoApi } from "./types";

type Monaco = MonacoApi;
type Colors = Record<string, string>;

let canvas: CanvasRenderingContext2D | null = null;

/** Any CSS colour as `#rrggbb` / `#rrggbbaa`; null when the browser cannot paint it. */
export function cssColorToHex(color: string): string | null {
    canvas ??= document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    if (!canvas || !color.trim()) return null;
    canvas.clearRect(0, 0, 1, 1);
    canvas.fillStyle = "#000";
    canvas.fillStyle = color.trim();
    canvas.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data;
    const hex = (n: number) => n.toString(16).padStart(2, "0");
    return `#${hex(r)}${hex(g)}${hex(b)}${a < 255 ? hex(a) : ""}`;
}

function token(name: string, fallback: string): string {
    const raw = getComputedStyle(document.documentElement).getPropertyValue(name);
    return cssColorToHex(raw) ?? fallback;
}

/** `#rrggbb` with an alpha byte (0..1); colours that already carry alpha keep theirs. */
function alpha(hex: string, a: number): string {
    return hex.length === 7 ? hex + Math.round(a * 255).toString(16).padStart(2, "0") : hex;
}

function editorColors(dark: boolean): Colors {
    const bg = token("--background", dark ? "#0b0f19" : "#ffffff");
    const fg = token("--foreground", dark ? "#f8fafc" : "#0b0f19");
    const muted = token("--muted-foreground", "#64748b");
    const border = token("--border", "#e5e7eb");
    const accent = token("--accent", "#eceef2");
    const blue = token("--accent-blue", "#2f6fd6");
    const popover = token("--popover", bg);
    const ring = token("--ring", "#94a3b8");
    return {
        "editor.background": bg,
        "editor.foreground": fg,
        "editorGutter.background": bg,
        "editorLineNumber.foreground": alpha(muted, 0.7),
        "editorLineNumber.activeForeground": fg,
        "editor.lineHighlightBackground": alpha(accent, dark ? 0.55 : 0.6),
        "editor.lineHighlightBorder": "#00000000",
        "editor.selectionBackground": alpha(blue, dark ? 0.35 : 0.22),
        "editor.inactiveSelectionBackground": alpha(blue, 0.12),
        "editor.selectionHighlightBackground": alpha(blue, 0.1),
        "editor.findMatchBackground": alpha(token("--accent-amber", "#e0a030"), 0.55),
        "editor.findMatchHighlightBackground": alpha(token("--accent-amber", "#e0a030"), 0.25),
        "editorCursor.foreground": fg,
        "editorWhitespace.foreground": alpha(muted, 0.35),
        "editorIndentGuide.background1": alpha(border, 0.9),
        "editorIndentGuide.activeBackground1": ring,
        "editorBracketMatch.background": alpha(blue, 0.12),
        "editorBracketMatch.border": alpha(blue, 0.5),
        "editorError.foreground": token("--destructive", "#dc2626"),
        "editorWarning.foreground": token("--accent-amber", "#d97706"),
        "editorInfo.foreground": blue,
        "editorOverviewRuler.border": "#00000000",
        "editorWidget.background": popover,
        "editorWidget.foreground": token("--popover-foreground", fg),
        "editorWidget.border": border,
        "editorHoverWidget.background": popover,
        "editorHoverWidget.border": border,
        "editorSuggestWidget.background": popover,
        "editorSuggestWidget.border": border,
        "editorSuggestWidget.selectedBackground": accent,
        "editorSuggestWidget.highlightForeground": blue,
        "list.hoverBackground": alpha(accent, 0.7),
        "list.activeSelectionBackground": accent,
        "list.activeSelectionForeground": fg,
        "list.focusOutline": "#00000000",
        "quickInput.background": popover,
        "menu.background": popover,
        "menu.foreground": token("--popover-foreground", fg),
        "menu.selectionBackground": accent,
        "menu.selectionForeground": token("--accent-foreground", fg),
        "menu.separatorBackground": border,
        "menu.border": border,
        "widget.shadow": dark ? "#00000066" : "#0f172a1f",
        "widget.border": border,
        "input.background": bg,
        "input.foreground": fg,
        "input.border": token("--input", border),
        "input.placeholderForeground": muted,
        "inputOption.activeBackground": alpha(blue, 0.18),
        "inputOption.activeBorder": "#00000000",
        "inputOption.activeForeground": fg,
        focusBorder: ring,
        "scrollbar.shadow": "#00000000",
        "scrollbarSlider.background": border,
        "scrollbarSlider.hoverBackground": ring,
        "scrollbarSlider.activeBackground": ring,
        "editorGutter.foldingControlForeground": muted,
        // Bracket-pair colours stay off; should Monaco colour pairs anyway, they keep the text tone.
        ...Object.fromEntries([1, 2, 3, 4, 5, 6].map((i) => [`editorBracketHighlight.foreground${i}`, muted])),
        "editorBracketHighlight.unexpectedBracket.foreground": token("--destructive", "#dc2626"),
    };
}

/** Token colours for the LaTeX/BibTeX/HyLiMo Monarch tokens (rules match by prefix, e.g. `keyword.latex`). */
function tokenRules(dark: boolean): { token: string; foreground?: string; fontStyle?: string }[] {
    const blue = token("--accent-blue-ink", dark ? "#6aa5f0" : "#2b62c0").slice(1, 7);
    const muted = token("--muted-foreground", "#64748b").slice(1, 7);
    const c = dark
        ? { tag: "4fc1b0", string: "8ccf7e", number: "e0b05a", variable: "c49af0", type: "4fc1b0", math: "e6a35c" }
        : { tag: "0f8a7a", string: "2f7d32", number: "b45309", variable: "7c3aed", type: "0f766e", math: "b25b00" };
    return [
        { token: "comment", foreground: muted, fontStyle: "italic" },
        { token: "keyword", foreground: blue },
        { token: "tag", foreground: c.tag },
        { token: "type", foreground: c.type },
        { token: "string", foreground: c.string },
        { token: "number", foreground: c.number },
        { token: "variable", foreground: c.variable },
        { token: "attribute.name", foreground: c.variable },
        { token: "attribute.value", foreground: c.string },
        { token: "math", foreground: c.math },
        { token: "keyword.math", foreground: c.math },
        { token: "delimiter", foreground: muted },
        { token: "delimiter.math", foreground: c.math },
        { token: "delimiter.curly.math", foreground: c.math },
        { token: "keyword.section", foreground: blue, fontStyle: "bold" },
        // HyLiMo (`@hylimo/monaco-editor-support`): calls, numbers, operators.
        { token: "entity.name.function", foreground: blue },
        { token: "constant.numerical", foreground: c.number },
        { token: "operator", foreground: muted },
        { token: "type.heading", fontStyle: "bold" },
        { token: "invalid", foreground: token("--destructive", "#dc2626").slice(1, 7) },
    ];
}

export const THEME = { light: "sqa-light", dark: "sqa-dark" } as const;

function isDark(): boolean {
    return document.documentElement.classList.contains("dark");
}

/** (Re)defines the theme of the app's current mode from the live tokens and switches to it. */
export function applyAppTheme(monaco: Monaco): void {
    const dark = isDark();
    const name = dark ? THEME.dark : THEME.light;
    monaco.editor.defineTheme(name, {
        base: dark ? "vs-dark" : "vs",
        inherit: true,
        rules: tokenRules(dark),
        colors: editorColors(dark),
    });
    monaco.editor.setTheme(name);
}

/** Follows the app theme for the lifetime of the page (one observer). */
export function followAppTheme(monaco: Monaco): void {
    applyAppTheme(monaco);
    let last = isDark();
    new MutationObserver(() => {
        if (isDark() === last) return;
        last = isDark();
        applyAppTheme(monaco);
    }).observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
}
