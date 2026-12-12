import { test, expect, uniq, expectEditorText, cursorLine, cursorToLineEnd, waitForEditor } from "../fixtures";

// Compiles through the dev compiler container (COMPILER_URL, see start-backend.sh); a first
// latexmk run with BibTeX takes a few seconds.
test.setTimeout(120_000);

test("an article project compiles, lists its warnings and syncs between PDF and source", async ({ authedPage: page }) => {
    const title = uniq("Article");
    await page.goto("/");
    await page.getByRole("button", { name: "New project" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByPlaceholder("Title").fill(title);
    await dialog.locator("[data-template='article']").click();
    await dialog.getByRole("button", { name: "Create" }).click();
    await expect(page).toHaveURL(/\/p\/[0-9a-f-]+\/files$/);
    await waitForEditor(page, "\\documentclass{article}");

    // A paragraph of its own (one source line) for SyncTeX, and a reference that does not exist.
    await cursorToLineEnd(page, "Write a short summary of the paper here.");
    await page.keyboard.insertText(" See Section~\\ref{missing}.");
    await page.keyboard.press("Escape");
    const refLine = Number(await cursorLine(page).innerText());
    await page.keyboard.press("Enter");
    await page.keyboard.press("Enter");
    await page.keyboard.insertText("Quokkas hop through the paragraph.");
    await page.keyboard.press("Escape");
    await page.keyboard.press("Enter");
    const quokkaLine = refLine + 2;
    await expect(cursorLine(page)).toHaveText(String(quokkaLine + 1));
    await expectEditorText(page, "\\ref{missing}");

    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 90_000 });

    // The PDF renders: a page canvas and the new text in its text layer.
    const pdfPage = page.locator("[data-page='1']");
    await expect(pdfPage.locator("canvas").first()).toBeVisible();
    const quokka = pdfPage.locator("span", { hasText: "Quokkas" }).first();
    await expect(quokka).toBeVisible({ timeout: 20_000 });

    // Problems: the undefined reference is a warning on its line; a click jumps there.
    await page.getByRole("button", { name: /^Compiled/ }).first().click();
    await page.getByRole("radio", { name: /^Warnings \d+$/ }).click();
    const warning = page.getByRole("button", { name: /reference .missing./i });
    await expect(warning).toBeVisible();
    await expect(warning).toContainText(`line ${refLine}`);
    await cursorToLineEnd(page, "\\documentclass");
    await expect(cursorLine(page)).toHaveText("1");
    await warning.click();
    await expect(cursorLine(page)).toHaveText(String(refLine));

    // SyncTeX PDF → source: a double-click on a word puts the cursor on its source line.
    await cursorToLineEnd(page, "\\documentclass");
    await expect(cursorLine(page)).toHaveText("1");
    await quokka.dblclick();
    await expect(cursorLine(page)).toHaveText(String(quokkaLine));
});
