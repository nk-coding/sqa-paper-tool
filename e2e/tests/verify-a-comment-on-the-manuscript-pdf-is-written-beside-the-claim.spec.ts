import type { Page } from "@playwright/test";
import { test, expect, uniq, apiProject, apiClaimOn, openProject } from "../fixtures";

/**
 * In Verify, the sentence's "PDF" view (the compiled manuscript) takes comments like the editor's PDF:
 * select words, *Comment*, and the form opens in the Verify view under the sentence; saved, the thread
 * is anchored on the LaTeX source of those words, and Verify stays on the claim.
 */
// Compiles through the dev compiler container (see start-backend.sh); the machine may be busy.
test.setTimeout(240_000);

const CLAIMED = "Quokkas are small marsupials that live on islands.";
const OTHER = "Wombats produce cubic droppings and dig long burrows.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", CLAIMED, "", OTHER, "\\end{document}", ""].join("\n");

const pdfText = (page: Page, text: string) => page.locator("[data-verify-sentence-pdf] [data-page] span", { hasText: text }).first();

test("a comment on a selection in Verify's manuscript PDF is written beside the claim", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("VerifyPdfComment"), { "main.tex": MAIN });
    const claim = await apiClaimOn(api, id, "main.tex", CLAIMED);
    await openProject(page, id, "Quokkas");
    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 150_000 });

    await page.goto(`/p/${id}/verify`);
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", claim, { timeout: 60_000 });
    await page.locator("[data-verify-view-switch]").getByRole("radio", { name: "PDF", exact: true }).click();
    await expect(pdfText(page, "Wombats")).toBeVisible({ timeout: 60_000 });

    const words = (await pdfText(page, "Wombats").boundingBox())!;
    await page.mouse.move(words.x + 1, words.y + words.height / 2);
    await page.mouse.down();
    await page.mouse.move(words.x + words.width - 2, words.y + words.height / 2, { steps: 8 });
    await page.mouse.up();
    await page.locator("[data-pdf-draft=comment]").click();

    const draft = page.locator("[data-verify-draft]");
    await expect(draft).toBeVisible({ timeout: 20_000 });
    await expect(draft.locator("textarea")).toBeFocused();
    await page.keyboard.type("Do wombats really do that?");
    await page.keyboard.press("Control+Enter");
    await expect(draft).toHaveCount(0, { timeout: 10_000 });

    await expect(page).toHaveURL(new RegExp(`/verify\\?item=${claim}$`));
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", claim);
    const threads: { anchor: { quote: string }; comments: { body: string }[] }[] = await (await api.get(`/api/projects/${id}/threads`)).json();
    const made = threads.find((t) => t.comments.some((c) => c.body === "Do wombats really do that?"));
    expect(made?.anchor.quote).toContain("Wombats");
});
