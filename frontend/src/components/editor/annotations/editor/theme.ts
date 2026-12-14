/**
 * Look of the annotation layer in Monaco, from the app's colour tokens (light/dark follow the
 * tokens). Subtle by default, stronger for the focused item. Claim underlines take their
 * colour from `claimTone` (one class per status). Suggestions take their author's colour
 * (`annot-tone-a<n>`, lib/trackChanges/overlay.ts; tone 0, the agent's, keeps red/green), and the
 * caret of the own tracked change being typed is drawn after its text (`annot-caret`) while the
 * native one, which Monaco puts before injected text, is hidden (`track-caret-ghost` on the editor).
 * Injected once per page. Owner: M3.
 */
import { ICON_PATHS, MARKER_STATES, markerLook } from "@/lib/annotations/review";
import { claimTone } from "@/lib/annotations/status";
import { CLAIM_STATUSES } from "@/lib/annotations/types";
import { AUTHOR_TONES } from "@/lib/trackChanges/overlay";

const tint = (v: string, pct: number) => `color-mix(in oklch, ${v} ${pct}%, transparent)`;
const icon = (paths: string) =>
    `url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`)}")`;
const ICONS = { accept: icon('<path d="M20 6 9 17l-5-5"/>'), reject: icon('<path d="M18 6 6 18"/><path d="m6 6 12 12"/>') };

const BASE = `
.annot-comment { background-color: ${tint("var(--accent-amber)", 14)}; border-bottom: 1px solid ${tint("var(--accent-amber)", 55)}; cursor: pointer; }
.annot-comment.annot-active { background-color: ${tint("var(--accent-amber)", 32)}; }
.annot-claim { --annot-tone: var(--muted-foreground); text-decoration: underline dotted var(--annot-tone) 2px; text-underline-offset: 3px; cursor: pointer; }
.annot-claim.annot-active { background-color: ${tint("var(--annot-tone)", 16)}; text-decoration-style: solid; }
.annot-comment.annot-fuzzy { border-bottom-style: dashed; }
.annot-claim.annot-fuzzy { text-decoration-style: dashed; }
.annot-del { text-decoration: line-through var(--destructive); background-color: ${tint("var(--destructive)", 8)}; cursor: pointer; }
.annot-del.annot-active { background-color: ${tint("var(--destructive)", 18)}; }
.annot-del.annot-fuzzy { border-bottom: 1px dashed ${tint("var(--destructive)", 55)}; }
.annot-ins { background-color: ${tint("var(--house-in)", 12)}; color: var(--house-in) !important; border-radius: 3px; cursor: pointer; }
.annot-btn { background-color: var(--muted-foreground); mask: center / 12px 12px no-repeat; -webkit-mask: center / 12px 12px no-repeat; cursor: pointer; }
.annot-btn.annot-accept { mask-image: ${ICONS.accept}; -webkit-mask-image: ${ICONS.accept}; }
.annot-btn.annot-reject { mask-image: ${ICONS.reject}; -webkit-mask-image: ${ICONS.reject}; }
.annot-btn.annot-accept:hover { background-color: var(--house-in); }
.annot-btn.annot-reject:hover { background-color: var(--destructive); }
.annot-dot { cursor: pointer; }
.annot-dot::after { content: ""; position: absolute; left: 3px; top: calc(50% - 3px); width: 6px; height: 6px; border-radius: 9999px; background-color: var(--muted-foreground); }
.annot-dot.is-thread::after { background-color: var(--accent-amber); }
.annot-dot.is-claim::after { background-color: var(--accent-blue); }
.annot-dot.is-suggestion::after { background-color: var(--house-in); }
.annot-menu { display: flex; gap: 2px; padding: 2px; border-radius: calc(var(--radius) - 2px); border: 1px solid var(--border);
  background-color: var(--popover); color: var(--popover-foreground); box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1);
  font-family: var(--font-sans, inherit); white-space: nowrap; }
.annot-menu button { font-size: 12px; line-height: 16px; padding: 4px 8px; border-radius: calc(var(--radius) - 4px); background: transparent; border: none; color: inherit; cursor: pointer; }
.annot-menu button:hover { background-color: var(--accent); }
`;

/** Review marks in the glyph margin: one icon per state (shape and colour), see `lib/annotations/review`. */
function reviewMarkCss(): string {
    const base = `.annot-vmark { cursor: pointer; }
.annot-vmark::after { content: ""; position: absolute; left: calc(50% - 6px); top: calc(50% - 6px); width: 12px; height: 12px;
  background-color: var(--annot-vmark); mask: center / 12px 12px no-repeat; -webkit-mask: center / 12px 12px no-repeat; }
.annot-claim.annot-rv-verified:not(.annot-fuzzy) { text-decoration-style: solid; }
.annot-claim.annot-rv-rejected:not(.annot-fuzzy) { text-decoration-style: wavy; }`;
    const states = MARKER_STATES.map((s) => {
        const img = icon(ICON_PATHS[s]);
        return `.annot-vmark.is-${s} { --annot-vmark: ${markerLook(s).cssVar}; }\n.annot-vmark.is-${s}::after { mask-image: ${img}; -webkit-mask-image: ${img}; }`;
    });
    return [base, ...states].join("\n");
}

/** Author colours of suggestions (tone 0 keeps the base red/green) and the tracked caret. */
const AUTHOR_VARS = ["var(--accent-blue)", "var(--chart-1)", "var(--chart-2)", "var(--chart-5)"];

function authorCss(): string {
    const tones = Array.from({ length: AUTHOR_TONES - 1 }, (_, i) => {
        const v = AUTHOR_VARS[i % AUTHOR_VARS.length];
        return `.annot-del.annot-tone-a${i + 1} { text-decoration-color: ${v}; background-color: ${tint(v, 8)}; }
.annot-ins.annot-tone-a${i + 1} { color: ${v} !important; background-color: ${tint(v, 12)}; }`;
    });
    const caret = `.track-caret-ghost .cursors-layer .cursor { opacity: 0 !important; }
.monaco-editor.focused .annot-caret { box-shadow: inset -2px 0 0 var(--vscode-editorCursor-foreground, var(--foreground)); border-top-right-radius: 0; border-bottom-right-radius: 0; }`;
    return [...tones, caret].join("\n");
}

/** The layer's stylesheet: the fixed rules plus one tone class per claim status and the review marks. */
export function annotationCss(): string {
    const tones = CLAIM_STATUSES.map((s) => `.annot-tone-${s} { --annot-tone: ${claimTone(s).cssVar}; }`).join("\n");
    return `${BASE}${tones}\n${reviewMarkCss()}\n${authorCss()}\n`;
}

const STYLE_ID = "annotation-layer-style";

/** Add the stylesheet to the page (once). */
export function ensureAnnotationStyles(): void {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = annotationCss();
    document.head.append(style);
}
