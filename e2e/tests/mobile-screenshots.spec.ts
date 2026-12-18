import path from "node:path";
import { test, expect } from "../fixtures";
import { INTRO, SECOND, apiComment, compiledProject, pdfWords, sheet, tab } from "../mobile";

/**
 * Design-review screenshots of the mobile shell (ADR 7) at 390 × 844. Runs only when SHOTS_DIR is set:
 *   SHOTS_DIR=/tmp/shots npx playwright test --project=phone mobile-screenshots
 */
const SHOTS_DIR = process.env.SHOTS_DIR;

test.describe.configure({ timeout: 300_000 });
test.skip(!SHOTS_DIR, "SHOTS_DIR not set");

test("screenshots of the PDF tab, a thread sheet and the Review tab", async ({ api, authedPage: page }) => {
    const shot = (name: string) => page.screenshot({ path: path.join(SHOTS_DIR!, `${name}.png`) });
    const { id } = await compiledProject(api, "Phone shots");
    await apiComment(api, id, "main.tex", INTRO, "Which islands exactly? Rottnest is the famous one.");
    await apiComment(api, id, "main.tex", SECOND, "Source for the cubic droppings?");

    await page.goto(`/p/${id}`);
    await expect(pdfWords(page, "Quokkas")).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(1500);
    await shot("pdf");

    await page.locator("[data-mobile-on-page]").tap();
    await expect(sheet(page)).toBeVisible();
    await page.waitForTimeout(400);
    await shot("pdf-page-items");
    await sheet(page).locator("[data-review-row]").first().tap();
    await expect(sheet(page).locator("[data-sheet-title]")).toHaveText("Comment · main.tex");
    await page.waitForTimeout(600);
    await shot("thread-sheet");
    await page.keyboard.press("Escape");

    await tab(page, "review").tap();
    await expect(page.locator("[data-review-row]").first()).toBeVisible();
    await page.waitForTimeout(400);
    await shot("review");

    await tab(page, "more").tap();
    await expect(sheet(page)).toBeVisible();
    await page.waitForTimeout(400);
    await shot("more");
});
