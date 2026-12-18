import { test, expect, uniq, apiProject, openProject } from "../fixtures";

// Guard (stacking scale, docs/develop/architecture.md "Stacking"): the drawn scrollbar of a page
// list sits under every tooltip. It used to be one overlay above everything, so a hint next to a
// scrolling side panel list was cut by the list's thumb.
const MAIN = "\\documentclass{article}\n\\begin{document}\nTooltip over thumb.\n\\end{document}\n";
const files = Object.fromEntries(Array.from({ length: 60 }, (_, i) => [`part-${String(i).padStart(2, "0")}.tex`, `Part ${i}.\n`]));

test("a tooltip over a scrolling side panel list is drawn above the list's scroll thumb", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Thumb"), { "main.tex": MAIN, ...files });
    await openProject(page, id, "Tooltip over thumb.");
    const tree = page.locator("[data-testid=side-panel] [role=tree]").first();
    await expect(tree.getByRole("treeitem", { name: "part-59.tex" })).toBeAttached();

    // The list that scrolls is the tree's nearest scrolling box; scrolling it shows its thumb.
    const scroller = await tree.evaluateHandle((el) => {
        for (let p: HTMLElement | null = el; p; p = p.parentElement) if (p.scrollHeight > p.clientHeight + 4 && getComputedStyle(p).overflowY !== "visible") return p;
        return el;
    });
    await scroller.evaluate((el) => el.scrollBy(0, 200));
    const bar = page.locator("[data-slot=scroll-thumb-layer] > div").first();
    await expect(bar).toHaveClass(/opacity-100/);

    await page.getByRole("button", { name: "Upload" }).first().focus();
    const tip = page.locator("[data-reka-popper-content-wrapper]:has([data-slot=tooltip-content])");
    await expect(tip).toBeVisible();

    // The z-index the page compares: that of the outermost positioned ancestor that sets one.
    const z = (el: typeof bar) => el.evaluate((e) => {
        let found = 0;
        for (let p: Element | null = e; p && p !== document.body; p = p.parentElement) {
            const s = getComputedStyle(p);
            if (s.position !== "static" && s.zIndex !== "auto") found = Number(s.zIndex);
        }
        return found;
    });
    expect(await z(tip)).toBeGreaterThan(await z(bar));
    // Where the two overlap, the hint is what is seen.
    const [a, b] = [await bar.boundingBox(), await tip.boundingBox()];
    if (a && b) {
        const left = Math.max(a.x, b.x), right = Math.min(a.x + a.width, b.x + b.width);
        const top = Math.max(a.y, b.y), bottom = Math.min(a.y + a.height, b.y + b.height);
        if (right > left && bottom > top) {
            const hit = await page.evaluate(([x, y]) => !!document.elementFromPoint(x, y)?.closest("[data-reka-popper-content-wrapper]"), [(left + right) / 2, (top + bottom) / 2]);
            expect(hit).toBe(true);
        }
    }
});
