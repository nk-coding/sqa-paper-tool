import type { Page } from "@playwright/test";
import { test, expect, uniq, apiProject, apiClaimOn, openProject, cursorLine, editorText } from "../fixtures";

// "Open in editor" from outside the editor (Verify, Related work → Claims) on a page where the
// editor has not been mounted yet: the file opens, the passage is selected and in view, and the PDF
// scrolls to its mark. Compiles through the dev compiler container; the machine may be busy.
test.setTimeout(300_000);

const TARGET = "Platypuses hunt their prey by electroreception.";
const FILLER = (n: number) => `Paragraph ${n} talks about wombats, quokkas and echidnas at some length so that it wraps a few times on the page.`;
const LINES = ["\\documentclass{article}", "\\begin{document}"];
for (let n = 1; n <= 90; n++) LINES.push(FILLER(n), "");
LINES.push(TARGET, "", "\\end{document}", "");
const MAIN = LINES.join("\n");
const TARGET_LINE = LINES.indexOf(TARGET) + 1;

async function compile(page: Page) {
    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 150_000 });
}

/** The editor shows the target selected on its line, and the PDF its claim mark in view. */
async function expectRevealed(page: Page) {
    await expect(cursorLine(page)).toHaveText(String(TARGET_LINE), { timeout: 30_000 });
    await expect.poll(() => editorText(page), { timeout: 10_000 }).toContain(TARGET);
    await expect(page.locator("[data-testid='code-editor']:visible .selected-text").first()).toBeVisible();
    await expect(page.getByTestId("pdf-pane").locator(".pdf-mark").first()).toBeInViewport({ timeout: 30_000 });
}

test("open in editor reveals the passage in the source and the PDF, also from a cold start", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Reveal"), { "main.tex": MAIN });
    const claim = await apiClaimOn(api, id, "main.tex", TARGET);
    await openProject(page, id, "Paragraph 1 ");
    await compile(page);

    // Verify on a fresh page: the editor has never been mounted.
    await page.goto(`/p/${id}/verify`);
    await expect(page.locator(`[data-verify-current][data-verify-id='${claim}']`)).toBeVisible({ timeout: 60_000 });
    await page.getByRole("button", { name: "Open in editor" }).click();
    await expectRevealed(page);

    // Warm: back to the top, then Verify through the rail (the editor stays mounted, hidden) and again.
    await page.keyboard.press("Control+Home");
    await expect(cursorLine(page)).toHaveText("1");
    await page.getByTestId("project-rail").locator('[data-section="verify"]').click();
    await expect(page.locator(`[data-verify-current][data-verify-id='${claim}']`)).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: "Open in editor" }).click();
    await expectRevealed(page);

    // Related work → Claims on a fresh page: a claim row opens it in the editor as well.
    await page.goto(`/p/${id}/related?tab=claims`);
    await page.locator(`[data-annot-row='${claim}'] button`, { hasText: "Platypuses" }).click();
    await expectRevealed(page);
});
