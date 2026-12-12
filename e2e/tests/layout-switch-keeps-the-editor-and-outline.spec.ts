import { test, expect, uniq, apiProject, openProject } from "../fixtures";

const MAIN = [
    "\\documentclass{article}", "\\begin{document}", "\\section{Alpha}", "Text.", "\\section{Beta}", "More text.", "\\end{document}", "",
].join("\n");

test("switching the layout keeps the Monaco editor and the outline mounted", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Layout"), { "main.tex": MAIN });
    await openProject(page, id, "\\section{Alpha}");
    const outline = page.locator("[data-testid=side-panel] [role=tree][aria-label=Outline] [role=treeitem]");
    await expect(outline).toHaveCount(2);

    // Mark the editor's DOM node and count outline items on every mutation: a remount loses the
    // mark, a rebuilt outline passes through zero items.
    await page.locator("[data-testid=code-editor]:visible .monaco-editor").evaluate((el) => (el.dataset.e2eMark = "kept"));
    await page.evaluate(() => {
        const w = window as unknown as { minOutline: number };
        w.minOutline = Infinity;
        new MutationObserver(() => {
            const n = document.querySelectorAll("[data-testid=side-panel] [role=tree][aria-label=Outline] [role=treeitem]").length;
            w.minOutline = Math.min(w.minOutline, n);
        }).observe(document.body, { subtree: true, childList: true });
    });

    const layout = page.getByRole("radiogroup", { name: "Layout" });
    for (const target of ["PDF", "Both", "Source", "Both"]) {
        await layout.getByRole("radio", { name: target, exact: true }).click();
        await expect(layout.getByRole("radio", { name: target, exact: true })).toHaveAttribute("aria-checked", "true");
    }
    await expect(page.locator("[data-testid=pdf-panel]")).toBeVisible();
    await expect(page.locator(".monaco-editor[data-e2e-mark=kept]")).toHaveCount(1);
    expect(await page.evaluate(() => (window as unknown as { minOutline: number }).minOutline)).toBeGreaterThan(0);
    await expect(outline).toHaveCount(2);
});
