import { test, expect, uniq, apiProject, apiClaimOn, waitForEditor } from "../fixtures";

// The machine may be loaded: cold Monaco, a fresh build of the frontend.
test.describe.configure({ timeout: 300_000 });

const COUNT = 40;
const sentence = (n: number) => `Claim sentence number ${n} reports what earlier work found.`;
const MAIN = ["\\documentclass{article}", "\\begin{document}", ...Array.from({ length: COUNT }, (_, i) => sentence(i + 1)), "\\end{document}", ""].join("\n");

test("Back from the editor reopens Verify on the claim that was selected, the queue scrolled as it was", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("VerifyBack"), { "main.tex": MAIN });
    const ids: string[] = [];
    for (let n = 1; n <= COUNT; n++) ids.push(await apiClaimOn(api, id, "main.tex", sentence(n)));

    await page.goto(`/p/${id}/verify`);
    const queue = page.locator("[data-verify-queue]");
    const current = page.locator("[data-verify-current]");
    await expect(current).toHaveAttribute("data-verify-id", ids[0], { timeout: 120_000 });

    // Scroll the queue well down and pick a claim there.
    await queue.evaluate((el) => (el.scrollTop = 1200));
    const picked = ids[24];
    await page.locator(`[data-verify-row="${picked}"]`).click();
    await expect(current).toHaveAttribute("data-verify-id", picked);
    await expect(page).toHaveURL(new RegExp(`/verify\\?item=${picked}$`));
    const top = await queue.evaluate((el) => el.scrollTop);
    expect(top).toBeGreaterThan(800);

    await page.keyboard.press("e"); // open the sentence in the editor
    await waitForEditor(page, "Claim sentence number");
    await expect(page).toHaveURL(/\/files/);

    await page.keyboard.press("Alt+ArrowLeft");
    await expect(page).toHaveURL(new RegExp(`/verify\\?item=${picked}$`), { timeout: 20_000 });
    await expect(current).toHaveAttribute("data-verify-id", picked, { timeout: 30_000 });
    await expect(page.locator(`[data-verify-row="${picked}"]`)).toHaveAttribute("aria-current", "true");
    await expect.poll(() => queue.evaluate((el) => el.scrollTop)).toBeGreaterThan(top - 2);
    expect(await queue.evaluate((el) => el.scrollTop)).toBeLessThan(top + 2);

    // Forward to the editor and back again: still that claim.
    await page.keyboard.press("Alt+ArrowRight");
    await expect(page).toHaveURL(/\/files/, { timeout: 20_000 });
    await page.keyboard.press("Alt+ArrowLeft");
    await expect(current).toHaveAttribute("data-verify-id", picked, { timeout: 30_000 });
});
