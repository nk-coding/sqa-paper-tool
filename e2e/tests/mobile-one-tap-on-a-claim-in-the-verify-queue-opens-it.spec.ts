import { test, expect, uniq, apiProject, apiClaimOn } from "../fixtures";
import { INTRO, MAIN, SECOND } from "../mobile";

/**
 * ADR 7 §3 on a phone: in the Verify queue one tap on a claim opens its claim screen, also when the
 * claim is not the selected one (the queue's address update must not cancel the opening).
 */
test("one tap on a claim that is not the selected one opens it", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PhoneTap"), { "main.tex": MAIN });
    await apiClaimOn(api, id, "main.tex", INTRO);
    const second = await apiClaimOn(api, id, "main.tex", SECOND);

    await page.goto(`/p/${id}/claims`);
    const row = page.locator(`[data-verify-row="${second}"]`);
    await expect(row).toBeVisible();
    await expect(row).not.toHaveAttribute("aria-current", "true");
    await row.tap();

    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", second);
    await expect(page).toHaveURL(new RegExp(`item=${second}.*open=1|open=1.*item=${second}`));
});
