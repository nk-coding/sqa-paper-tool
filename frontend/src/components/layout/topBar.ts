/**
 * The top bar of every shell page (the project workbench and the global pages alike), one row of
 * this height above the sheets, so the sheets' top edge and the bar's centre line are the same
 * everywhere. It shares the rail's grid: the page starts 4 px down like the rail's padding, the
 * bar is the logo's cell (36 px; its controls h-7, centred) and the 4 px below it are the rail's
 * gap, so the sheets start with the first rail item (4 + 36 + 4 = 44 px). In the installed app with
 * window controls in the top row, the row is the title bar (`--top-row`, `--shell-top` in index.css)
 * and every bar carries `v-titlebar-inset` (windowControls.ts).
 */
export const TOP_BAR = "titlebar-drag mb-1 flex h-[var(--top-row)] shrink-0 items-center gap-2 px-1 whitespace-nowrap";

/** The padding around a shell page's content (beside the rail): the rail's 4 px. */
export const SHELL_PAD = "pt-[var(--shell-top)] pr-1 pb-1";

/** For a resize handle of columns that start with the top bar: its highlight starts with the sheets. */
export const SASH_BELOW_BAR = { "--sash-top": "calc(var(--top-row) + 0.25rem)" } as const;
