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

const margin = (page: Page) => page.locator("[data-review-margin]");
const toggle = (page: Page) => page.locator("[data-review-toggle]");

test("comments and claims live in the review margin, which opens by itself for a file with items", async ({ api, browser, authedPage: page }) => {
    test.slow(); // three page loads (owner, second browser, reload): longer than one default budget
    const { id } = await apiProject(api, uniq("Annotations"), { "main.tex": MAIN });
    await openProject(page, id, COMMENTED);

    // Closed by default, and a file without items does not open it.
    await expect(toggle(page)).toHaveAttribute("aria-pressed", "false");
    await expect(margin(page)).toBeHidden();

    // Comment on a selection: the draft opens the margin, the thread lands there, the passage is marked.
    await selectLineAndPick(page, COMMENTED, "Comment");
    await expect(margin(page)).toBeVisible();
    await margin(page).getByPlaceholder("Write a comment (Ctrl+Enter saves)").fill("Are they, though?");
    await margin(page).getByRole("button", { name: "Save" }).click();
    const thread = margin(page).locator("[data-margin-card]", { hasText: "Are they, though?" });
    await expect(thread).toBeVisible();
    await expectDecoratedText(page, "annot-comment", COMMENTED);
    await expect(toggle(page).locator("[data-review-count]")).toHaveText("1");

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
    await expect(margin(page)).toBeVisible(); // remembered per project
    await expect(page.getByText(/^Orphaned/)).toHaveCount(0);

    // Link a free claim: its card shows up in the margin, unchecked.
    await selectLineAndPick(page, CLAIMED, "Link claim…");
    // The kind is a ui-kit Select (no native value): its trigger carries the chosen kind.
    await expect(margin(page).getByRole("combobox", { name: "Kind" })).toHaveAttribute("data-claim-kind", "free");
    await margin(page).getByRole("button", { name: "Save", exact: true }).click();
    await expect(margin(page).locator("[data-margin-card]", { hasText: "unchecked" })).toBeVisible();
    const listed = await (await api.get(`/api/projects/${id}/claims`)).json();
    expect(listed).toEqual([expect.objectContaining({ kind: "free", anchor: expect.objectContaining({ quote: CLAIMED }) })]);
    await expectDecoratedText(page, "annot-claim", CLAIMED);
    await expect(toggle(page).locator("[data-review-count]")).toHaveText("2");

    // The toggle hides it; somebody opening the project for the first time gets it opened by itself.
    await toggle(page).click();
    await expect(margin(page)).toBeHidden();
    const fresh = await browser.newContext({ locale: "en-US", viewport: { width: 1440, height: 900 } });
    await fresh.addInitScript(() => localStorage.setItem("sqa-papers-language", "en"));
    const other = await fresh.newPage();
    try {
        await signIn(other);
        await openProject(other, id, COMMENTED);
        await expect(margin(other)).toBeVisible();
        await expect(margin(other).locator("[data-margin-card]", { hasText: "Are they, though?" })).toBeVisible();
    } finally {
        await fresh.close();
    }
});
