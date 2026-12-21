import type { Page } from "@playwright/test";
import { test, expect, uniq, apiProject } from "../fixtures";

// Guard (docs/develop/architecture.md "Stacking"): the drawn scrollbar stands in one layer outside every
// dialog, so a press on it used to count as a press outside the dialog and closed it.
const MAIN = "\\documentclass{article}\n\\begin{document}\nThumb in a dialog.\n\\end{document}\n";

/** The dialog's section box: how far it is scrolled, and the middle of its drawn thumb. */
async function thumbOf(page: Page) {
    const box = page.getByRole("dialog").locator(".overflow-auto").first();
    await box.hover();
    const thumb = page.locator("[data-slot=scroll-thumb-layer] > .opacity-100 .bg-border").first();
    await expect(thumb).toBeVisible();
    const b = (await thumb.boundingBox())!;
    return { top: () => box.evaluate((el) => el.scrollTop), x: b.x + b.width / 2, y: b.y + b.height / 2 };
}

test("dragging the scroll thumb of the project settings' agent tokens scrolls them and keeps the dialog open", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("DialogThumb"), { "main.tex": MAIN });
    await page.setViewportSize({ width: 1280, height: 420 });
    await page.goto(`/p/${id}/files?projectSettings=tokens`);
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();

    const thumb = await thumbOf(page);
    expect(await thumb.top()).toBe(0);
    await page.mouse.move(thumb.x, thumb.y);
    await page.mouse.down();
    await page.mouse.move(thumb.x, thumb.y + 60, { steps: 5 });
    expect(await thumb.top()).toBeGreaterThan(20);
    // Released beside the dialog: still the end of the drag, not a click outside.
    await page.mouse.move(5, thumb.y + 60, { steps: 3 });
    await page.mouse.up();
    await page.waitForTimeout(400);
    await expect(dialog).toBeVisible();

    // A press on the veil still closes it.
    await page.mouse.click(5, 200);
    await expect(dialog).toBeHidden();
});
