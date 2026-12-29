import { test, expect, uniq, apiProject, apiClaimOn, waitForEditor } from "../fixtures";

test.describe.configure({ timeout: 120_000 });

const SENTENCE = "Attention alone is enough to translate well.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", SENTENCE, "\\end{document}", ""].join("\n");

test("a link to a claim opens the closed Review panel with the claim's card expanded", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Claim link"), { "main.tex": MAIN });
    const claimId = await apiClaimOn(api, id, "main.tex", SENTENCE);
    await page.goto(`/p/${id}/files?claim=${claimId}`);
    await waitForEditor(page, SENTENCE);
    const card = page.locator(`[data-review-panel] [data-review-item="${claimId}"]`);
    await expect(card).toBeVisible({ timeout: 30_000 });
    await expect(card.locator("[data-claim-add-evidence]")).toBeVisible(); // only an opened card has its actions
});
