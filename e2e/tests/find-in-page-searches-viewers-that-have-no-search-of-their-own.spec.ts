import { test, expect, readySamplePaper, uniq, apiRelatedProject } from "../fixtures";

// Guard (docs/develop/architecture.md "Find in page"): Ctrl+F in the paper reader's structure panel opens
// the app's find bar there, marks the hits with the Highlight API and steps through them; Ctrl+F in
// the PDF beside it stays the PDF's own search.
test.describe.configure({ timeout: 300_000 });

test("Ctrl+F in the structure panel finds in its rows, in the PDF it searches the PDF", async ({ api, authedPage: page }) => {
    const { id } = await apiRelatedProject(api, uniq("Find"));
    const paper = await readySamplePaper(api, id);
    await page.goto(`/p/${id}/related/${paper.id}`);
    await page.getByRole("tab", { name: /References/ }).click();
    const scope = page.locator("[data-findable]");
    await scope.getByText(/Neural machine translation/i).first().click({ position: { x: 2, y: 2 } });

    await page.keyboard.press("Control+f");
    const bar = scope.locator("[data-find-bar]");
    await expect(bar).toBeVisible();
    await bar.getByRole("textbox").fill("translation");
    await expect(bar.locator("[data-find-count]")).toHaveText(/^1 \/ \d+$/);
    const total = Number((await bar.locator("[data-find-count]").textContent())!.split("/")[1]);
    expect(total).toBeGreaterThan(1);
    expect(await page.evaluate(() => CSS.highlights.get("find-match")?.size ?? 0)).toBe(total);
    await bar.getByRole("textbox").press("Shift+Enter");
    await expect(bar.locator("[data-find-count]")).toHaveText(`${total} / ${total}`);

    await bar.getByRole("textbox").press("Escape");
    await expect(bar).toHaveCount(0);
    expect(await page.evaluate(() => CSS.highlights.get("find-match")?.size ?? 0)).toBe(0);

    // The PDF keeps its own search.
    await page.locator("[data-testid=pdf-panel], .pdf-page").first().click({ position: { x: 40, y: 40 } });
    await page.keyboard.press("Control+f");
    await expect(page.getByPlaceholder("Search in document …")).toBeVisible();
    await expect(scope.locator("[data-find-bar]")).toHaveCount(0);
});
