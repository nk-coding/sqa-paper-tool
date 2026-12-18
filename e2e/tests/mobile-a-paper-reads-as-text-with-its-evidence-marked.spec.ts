import { test, expect, uniq, apiProject, readySamplePaper, SAMPLE_PDF } from "../fixtures";
import { CLAIM_MAIN, apiClaimOnSample, phoneFit, sheet, tab } from "../mobile";

/**
 * ADR 7 §3/§5 on a phone: the Literature tab lists the papers; a paper opens as Text (the extracted
 * structure reflowed) with the sentence a claim cites marked, its pill opening the claim; PDF is the
 * other view; "Ask the agent" starts a chat scoped to it. The Text | PDF switch and the ask share one
 * slim bar: small to look at, each still a 44 px target. A paper without a PDF says exactly that (not
 * "not analysed yet") and takes one from an editor, which opens in the PDF view at once.
 */
test.describe.configure({ timeout: 300_000 });

test("a paper reads as text with its cited sentence marked, and the agent can be asked about it", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PhoneReader"), { "main.tex": CLAIM_MAIN });
    const paper = await readySamplePaper(api, id);
    const { key } = await apiClaimOnSample(api, id, paper.id);

    await page.goto(`/p/${id}`);
    await tab(page, "literature").tap();
    await expect(page).toHaveURL(new RegExp(`/p/${id}/related$`));
    await page.locator("[data-related-sidebar] [data-row-main]").first().tap();
    await expect(page).toHaveURL(new RegExp(`/p/${id}/related/${paper.id}$`));

    await expect(page.locator("[data-reader-mode]").getByRole("radio", { name: "Text" })).toHaveAttribute("aria-checked", "true");
    const bar = page.locator("[data-reader-bar]");
    expect((await bar.boundingBox())!.height, "reader bar").toBeLessThanOrEqual(48);
    expect((await bar.locator("[data-reader-mode]").boundingBox())!.height, "switch as drawn").toBeLessThanOrEqual(32);
    await expect(bar.locator("[data-reader-ask]")).toBeVisible();
    expect((await phoneFit(page)).small, "44 px tap targets").toEqual([]);
    const text = page.locator("[data-paper-text]");
    await expect(text).toContainText("dominant sequence transduction models", { timeout: 30_000 });
    const cited = text.locator(`[data-text-key="${key}"]`);
    await expect(cited).toHaveAttribute("data-evidence", "true");
    await text.locator("[data-evidence-pill]").first().tap();
    await expect(sheet(page).locator("[data-sheet-title]")).toHaveText("Claim · main.tex");
    await page.keyboard.press("Escape");

    await page.locator("[data-reader-mode]").getByRole("radio", { name: "PDF" }).tap();
    await expect(page.locator("[data-page] canvas").first()).toBeVisible({ timeout: 30_000 });

    await page.locator("[data-reader-ask]").tap();
    await expect(page).toHaveURL(new RegExp(`/p/${id}/chat\\?papers=${paper.id}$`));
    await expect(page.locator("[data-chat-start]")).toBeVisible();
});

test("a paper without a PDF says so and an editor uploads one from the reader", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PhoneNoPdf"), { "main.tex": CLAIM_MAIN });
    const added = await (await api.post(`/api/projects/${id}/papers`, { data: { identifier: "arXiv:1706.03762" } })).json();
    const paperId: string = added.paper?.id ?? added.id;

    await page.goto(`/p/${id}/related/${paperId}`);
    const empty = page.locator("[data-reader-no-pdf]");
    await expect(empty).toContainText("no PDF yet");
    await expect(page.locator("[data-reader-bar]")).toHaveCount(0);
    await expect(page.getByText("analysis is still running")).toHaveCount(0);

    await empty.locator('input[type="file"]').setInputFiles(SAMPLE_PDF);
    await expect(page.locator("[data-reader-bar]")).toBeVisible({ timeout: 30_000 });
    await page.locator("[data-reader-mode]").getByRole("radio", { name: "PDF" }).tap();
    await expect(page.locator("[data-page] canvas").first()).toBeVisible({ timeout: 30_000 });
});
