import type { Page } from "@playwright/test";
import { test, expect, uniq, apiProject, openProject, cursorLine, cursorToLineEnd } from "../fixtures";

// The manuscript PDF in a window of its own (docs/develop/pdf-window.md). Compiles through the dev
// compiler container (see start-backend.sh); the machine may be busy.
test.setTimeout(300_000);

const FIRST = "Quokkas hop through the first paragraph.";
const SECOND = "Wombats dig long burrows in the second one.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", FIRST, "", SECOND, "\\end{document}", ""].join("\n");
const FIRST_LINE = 3;

const pdfText = (where: Page | ReturnType<Page["getByTestId"]>, text: string) => where.locator("[data-page='1'] span", { hasText: text }).first();

async function compile(page: Page) {
    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 150_000 });
}

/** Select a word of the PDF by dragging over it. */
async function selectWord(win: Page, text: string) {
    const box = (await pdfText(win, text).boundingBox())!;
    await win.mouse.move(box.x + 1, box.y + box.height / 2);
    await win.mouse.down();
    await win.mouse.move(box.x + box.width - 2, box.y + box.height / 2, { steps: 8 });
    await win.mouse.up();
}

test("the manuscript PDF opens in a window of its own that follows builds and SyncTeX with the editor tab", async ({ api, authedPage: page }) => {
    const title = uniq("PdfWindow");
    const { id } = await apiProject(api, title, { "main.tex": MAIN });
    await openProject(page, id, "Wombats");
    await compile(page);
    const pane = page.getByTestId("pdf-pane");
    await expect(pdfText(pane, "Wombats")).toBeVisible({ timeout: 30_000 });

    // Open: a window of its own on /p/<id>/pdf, named after the area and the project; the editor
    // takes the PDF pane's space and offers to show the PDF here again.
    const [win] = await Promise.all([page.waitForEvent("popup"), pane.locator("[data-pdf-window-open]").click()]);
    await expect(win).toHaveURL(new RegExp(`/p/${id}/pdf\\?from=`));
    await expect(pdfText(win, "Wombats")).toBeVisible({ timeout: 30_000 });
    await expect(win).toHaveTitle(`PDF · ${title}`);
    await expect(win.getByTestId("project-rail")).toHaveCount(0);
    await expect(page.locator("[data-pdf-window-notice]")).toBeVisible();
    await expect(page.getByTestId("pdf-panel")).toHaveAttribute("data-state", "collapsed");

    // Forward search from the editor marks the line in the window.
    await cursorToLineEnd(page, SECOND);
    await page.keyboard.press("Control+Alt+Enter");
    await expect(win.locator(".pdf-mark").first()).toBeVisible({ timeout: 20_000 });

    // Inverse search: a double-click in the window puts the editor tab's cursor on that line.
    await cursorToLineEnd(page, "\\documentclass");
    await expect(cursorLine(page)).toHaveText("1");
    await pdfText(win, "Quokkas").dblclick();
    await expect(cursorLine(page)).toHaveText(String(FIRST_LINE), { timeout: 20_000 });

    // A selection in the window drafts a comment in the editor tab's Review panel.
    await selectWord(win, "Quokkas");
    await win.locator("[data-pdf-draft=comment]").click();
    await expect(page.locator("[data-review-panel] [data-review-draft]")).toBeVisible({ timeout: 20_000 });
    await page.keyboard.press("Escape");

    // A new build reaches the window by itself.
    await cursorToLineEnd(page, SECOND);
    await page.keyboard.insertText(" Echidnas lay eggs.");
    await compile(page);
    await expect(pdfText(win, "Echidnas")).toBeVisible({ timeout: 60_000 });

    // Show here: the window closes, the pane comes back with the newest PDF.
    await Promise.all([win.waitForEvent("close"), page.locator("[data-pdf-window-reattach]").click()]);
    await expect(page.locator("[data-pdf-window-notice]")).toHaveCount(0);
    await expect(page.getByTestId("pdf-panel")).not.toHaveAttribute("data-state", "collapsed");
    await expect(pdfText(pane, "Echidnas")).toBeVisible({ timeout: 30_000 });
});
