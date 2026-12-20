import type { Page } from "@playwright/test";
import {
    test, expect, uniq, apiProject, projectFileText, expectDecoratedText, cursorToLineEnd, openProject, waitForEditor, signIn,
} from "../fixtures";

const COMMENTED = "Quokkas are small marsupials.";
const CLAIMED = "Wombats produce cubic droppings.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", COMMENTED, "", CLAIMED, "\\end{document}", ""].join("\n");

/** Selects the whole editor line holding `text` and picks an entry of the selection menu. */
async function selectLineAndPick(page: Page, text: string, entry: string): Promise<void> {
    await cursorToLineEnd(page, text);
    for (let i = 0; i < 3; i++) await page.keyboard.press("Shift+Home"); // a narrow editor wraps the line
    await page.locator(".annot-menu:visible").getByRole("button", { name: entry, exact: true }).click();
}

const panel = (page: Page) => page.locator("[data-review-panel]");
const railItem = (page: Page) => page.locator('[data-testid="project-rail"] [data-section="review"]');
const count = (page: Page) => railItem(page).locator("[data-review-count]");

test("comments and claims live in the rail's Review panel, level with their lines, and nothing opens it by itself", async ({ api, browser, authedPage: page }) => {
    test.slow(); // three page loads (owner, second browser, reload): longer than one default budget
    const { id } = await apiProject(api, uniq("Annotations"), { "main.tex": MAIN });
    await openProject(page, id, COMMENTED);

    // Closed by default: the side panel shows the files.
    await expect(railItem(page)).not.toHaveAttribute("aria-current", "page");
    await expect(panel(page)).toHaveCount(0);

    // Comment on a selection: written in a popover at the selection, the side panel stays on the files.
    await selectLineAndPick(page, COMMENTED, "Comment");
    const popover = page.locator("[data-draft-popover]");
    await expect(popover.getByPlaceholder("Write a comment (Ctrl+Enter saves)")).toBeFocused();
    await expect(panel(page)).toHaveCount(0);
    await page.keyboard.type("Are they, though?");
    await page.keyboard.press("Control+Enter");
    await expect(popover).toHaveCount(0);
    await expectDecoratedText(page, "annot-comment", COMMENTED);
    await expect(count(page)).toHaveText("1");
    await expect(panel(page)).toHaveCount(0);
    // The rail item opens the panel, and the new thread is listed there.
    await railItem(page).click();
    await expect(railItem(page)).toHaveAttribute("aria-current", "page");
    const card = panel(page).locator("[data-margin-card]", { hasText: "Are they, though?" });
    await expect(card).toBeVisible();
    // This file: the card sits level with its line in the editor, although the panel is on the left.
    const line = page.locator(".view-line", { hasText: COMMENTED }).first();
    await expect.poll(async () => {
        const [c, l] = [await card.boundingBox(), await line.boundingBox()];
        return c && l ? Math.abs(c.y - l.y) : Infinity;
    }, { timeout: 10_000 }).toBeLessThan(24);

    // Typing before the passage moves the anchor along, live and on the server. (A click below
    // first: the selection menu still covers the line above the selection.)
    await cursorToLineEnd(page, CLAIMED);
    await expect(page.locator(".annot-menu:visible")).toHaveCount(0);
    await cursorToLineEnd(page, "\\begin{document}");
    await page.keyboard.press("Enter");
    await page.keyboard.insertText("A new opening sentence pushes everything down.");
    await expectDecoratedText(page, "annot-comment", COMMENTED);
    const threads = await (await api.get(`/api/projects/${id}/threads`)).json();
    expect(threads).toEqual([expect.objectContaining({ anchor: expect.objectContaining({ quote: COMMENTED }) })]);
    expect(threads[0].anchor.state).not.toBe("orphaned");
    await expect.poll(() => projectFileText(api, id, "main.tex")).toContain("A new opening sentence");
    await page.reload();
    await waitForEditor(page, "A new opening sentence");
    await expectDecoratedText(page, "annot-comment", COMMENTED);
    await expect(panel(page)).toBeVisible(); // the side panel's section is part of the address
    await expect(page.getByText(/^Orphaned/)).toHaveCount(0);

    // Link a free claim: its row shows up in the panel, opened and unchecked.
    await selectLineAndPick(page, CLAIMED, "Link claim…");
    // The kind is a ui-kit Select (no native value): its trigger carries the chosen kind.
    await expect(panel(page).getByRole("combobox", { name: "Kind" })).toHaveAttribute("data-claim-kind", "free");
    await panel(page).getByRole("button", { name: "Save", exact: true }).click();
    await expect(panel(page).locator("[data-review-item][data-expanded]", { hasText: "unchecked" })).toBeVisible();
    const listed = await (await api.get(`/api/projects/${id}/claims`)).json();
    expect(listed).toEqual([expect.objectContaining({ kind: "free", anchor: expect.objectContaining({ quote: CLAIMED }) })]);
    await expectDecoratedText(page, "annot-claim", CLAIMED);
    await expect(count(page)).toHaveText("1"); // an unverified claim waits in the Claims area, not here

    // The rail item closes it; somebody opening the project for the first time does not get it opened by itself.
    await railItem(page).click();
    await expect(panel(page)).toBeHidden();
    const fresh = await browser.newContext({ locale: "en-US", viewport: { width: 1440, height: 900 } });
    await fresh.addInitScript(() => localStorage.setItem("sqa-papers-language", "en"));
    const other = await fresh.newPage();
    try {
        await signIn(other);
        await openProject(other, id, COMMENTED);
        await expect(panel(other)).toHaveCount(0);
        await railItem(other).click();
        await expect(panel(other).locator("[data-review-item]", { hasText: "Are they, though?" })).toBeVisible();
    } finally {
        await fresh.close();
    }
});
