import { test, expect, uniq, apiProject, readySamplePaper } from "../fixtures";
import { CLAIM_MAIN, apiClaimOnSample, sheet, tab } from "../mobile";

/**
 * ADR 7 §3/§5, decision 4 on a phone: Verify claims (from More) lists the queue; a row opens the claim
 * screen with its passage, its evidence on a tab and the verdict buttons; Verify records the verdict.
 * Back returns to the queue.
 */
test.describe.configure({ timeout: 300_000 });

test("a claim gets its verdict on a phone", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PhoneVerify"), { "main.tex": CLAIM_MAIN });
    const paper = await readySamplePaper(api, id);
    const { claim } = await apiClaimOnSample(api, id, paper.id);

    await page.goto(`/p/${id}`);
    await tab(page, "more").tap();
    await sheet(page).locator("[data-more=verify]").tap();
    await expect(page).toHaveURL(new RegExp(`/p/${id}/claims`));
    await page.locator(`[data-verify-row="${claim}"]`).tap();

    const current = page.locator("[data-verify-current]");
    await expect(current).toHaveAttribute("data-verify-id", claim);
    await expect(current.locator("[data-verify-hit]").first()).toContainText("Transformer relies entirely");
    await current.locator("[data-verify-tabs]").getByRole("radio", { name: "Evidence" }).tap();
    await expect(current.locator("[data-verify-evidence]")).toBeVisible();
    await current.locator("[data-verify-action=verify]").tap();

    await expect.poll(async () => {
        const claims: { id: string; review: { status: string } }[] = await (await api.get(`/api/projects/${id}/claims`)).json();
        return claims.find((c) => c.id === claim)?.review.status;
    }, { timeout: 30_000 }).toBe("verified");
    await page.locator("[data-mobile-back]").tap();
    await expect(page.locator("[data-verify-queue]")).toBeVisible();
});
