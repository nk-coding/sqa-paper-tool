import { test, expect } from "../fixtures";
import { INTRO, SECOND, compiledProject, pdfWords, selectInPdf, sheet, tab } from "../mobile";

/**
 * ADR 7 §3/§5 on a phone: a project opens on the PDF tab (no rail, the tab bar instead); selecting
 * text in the PDF offers Comment · Claim · Suggest below the selection; Comment opens the draft in a
 * sheet, and saving anchors the comment on the LaTeX source, where the desktop finds it too. The
 * comment's thread then shows in the sheet, with the @mention autocomplete above its reply box.
 */
test.setTimeout(240_000);

test("a project opens on the PDF tab, and a PDF selection becomes a saved comment", async ({ api, authedPage: page }) => {
    const { id } = await compiledProject(api, "PhonePdf");
    await page.goto(`/p/${id}`);

    await expect(tab(page, "pdf")).toHaveAttribute("aria-current", "page");
    await expect(page.getByTestId("project-rail")).toHaveCount(0);
    await expect(pdfWords(page, "Quokkas")).toBeVisible({ timeout: 30_000 });

    await selectInPdf(page, "Quokkas");
    const bar = page.locator("[data-selection-popover]");
    await expect(bar).toBeVisible();
    // Below the selection, clear of the system's own menu above it.
    const words = (await pdfWords(page, "Quokkas").boundingBox())!;
    expect((await bar.boundingBox())!.y).toBeGreaterThan(words.y + words.height - 1);
    await bar.locator("[data-pdf-draft=comment]").tap();

    const draft = sheet(page);
    await expect(draft.locator("[data-sheet-title]")).toHaveText("New comment");
    await expect(draft).toContainText("Quokkas");
    await draft.getByPlaceholder(/comment/i).fill("Are they really that small?");
    await draft.getByRole("button", { name: "Save" }).tap();

    // Saved: the sheet shows the new thread.
    await expect(sheet(page).locator("[data-sheet-title]")).toHaveText("Comment · main.tex");
    await expect(sheet(page)).toContainText("Are they really that small?");
    const threads = await (await api.get(`/api/projects/${id}/threads`)).json();
    expect(threads).toHaveLength(1);
    expect(threads[0].anchor.quote).toContain("Quokkas");
    expect(threads[0].anchor.quote).not.toContain(SECOND.slice(0, 7));
    expect(INTRO).toContain(threads[0].anchor.quote.trim());
});
