/**
 * ONE look for every tab strip (the editor's file tabs, every `Tabs` switch): tabs float as pills on
 * their header band, never joined to the surface below. The active tab is a rounded pill in the
 * sheet's own colour with a hairline edge, inactive tabs are muted text that get a fainter pill on
 * hover. No bars, no shadow; the state is told by fill, edge and text colour together.
 *
 * `data-state="active"` marks the active tab (reka sets it on `TabsTrigger`; the editor strip sets
 * it itself), so one class string serves both. Segmented switches are not tabs (`Segmented.vue`).
 */
export const TAB_PILL = [
    "inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md px-2 text-xs whitespace-nowrap select-none",
    "text-tab-fg-muted outline-none transition-colors hover:bg-tab-hover hover:text-foreground",
    "focus-visible:ring-3 focus-visible:ring-ring/50",
    "data-[state=active]:bg-tab-active data-[state=active]:text-foreground",
    "data-[state=active]:shadow-[inset_0_0_0_1px_var(--tab-edge)]",
].join(" ");

/** The row the pills sit in: no fill of its own (the band shows through), a small gap between pills. */
export const TAB_STRIP = "inline-flex w-fit items-center gap-1";

/**
 * Where a key moves the focus in a horizontal tab strip (WAI-ARIA tabs, automatic activation):
 * arrows step and wrap, Home/End jump to the ends; null for any other key or an empty strip.
 */
export function tabKeyTarget(key: string, index: number, count: number): number | null {
    if (count === 0) return null;
    if (key === "ArrowRight") return (index + 1) % count;
    if (key === "ArrowLeft") return (index - 1 + count) % count;
    if (key === "Home") return 0;
    if (key === "End") return count - 1;
    return null;
}
