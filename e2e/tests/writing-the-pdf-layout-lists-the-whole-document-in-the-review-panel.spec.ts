import type { APIRequestContext, Page } from "@playwright/test";
import { test, expect, uniq, apiProject, openProject } from "../fixtures";

/**
 * ADR 11 §2a (ADR 5's placement and alignment carried over): in the PDF layout the rail's Review panel
 * shows the whole document's items (every file the PDF is built from) as cards level with their
 * passages in the PDF; items the PDF does not show are pinned as "Not in the PDF", and the scope switch
 * is gone. Opening a card marks its passage without opening the source; *Show in source* opens it
 * beside the PDF. Every listed item's passage is marked faintly in the PDF: hovering it marks the card,
 * clicking it opens the card. A comment on a PDF selection is written in a popover, the layout stays.
 * The editor and the PDF keep their width.
 */
// Compiles through the dev compiler container (see start-backend.sh); the machine may be busy.
test.setTimeout(240_000);

const INTRO = "Quokkas are small marsupials that live on islands.";
const CHAPTER = "Wombats produce cubic droppings and dig long burrows.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", INTRO, "", "\\input{chapter}", "\\end{document}", ""].join("\n");
const FILES = { "main.tex": MAIN, "chapter.tex": `\\section{Burrows}\n${CHAPTER}\n`, "notes.md": "Remember the echidnas.\n" };

async function comment(api: APIRequestContext, projectId: string, path: keyof typeof FILES, text: string) {
    const files: { id: string; path: string }[] = await (await api.get(`/api/projects/${projectId}/files`)).json();
    const start = FILES[path].indexOf(text);
    const res = await api.post(`/api/projects/${projectId}/threads`, {
        data: { file_id: files.find((f) => f.path === path)!.id, start, end: start + text.length, body: `About: ${text.slice(0, 14)}` },
    });
    expect(res.ok(), `thread create failed: ${res.status()} ${await res.text()}`).toBeTruthy();
}

const panel = (page: Page) => page.locator("[data-review-panel]");
const reviewItem = (page: Page) => page.getByTestId("project-rail").locator('[data-section="review"]');
const pdfText = (page: Page, text: string) => page.getByTestId("pdf-pane").locator("[data-page] span", { hasText: text }).first();

/** A project with a comment in each of its three files, compiled, in the PDF layout with the Review panel open. */
async function openPanel(api: APIRequestContext, page: Page, name: string) {
    const { id } = await apiProject(api, uniq(name), FILES);
    await comment(api, id, "main.tex", INTRO);
    await comment(api, id, "chapter.tex", CHAPTER);
    await comment(api, id, "notes.md", "echidnas");
    await openProject(page, id, "Quokkas");
    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 150_000 });
    await expect(pdfText(page, "Wombats")).toBeVisible({ timeout: 30_000 });

    await page.getByRole("radiogroup", { name: "Layout" }).getByRole("radio", { name: "PDF", exact: true }).click();
    await reviewItem(page).click();
    await expect(panel(page)).toBeVisible();
}

test("the PDF layout shows the whole document's review items as cards level with the PDF, and pins what the PDF does not show", async ({ api, authedPage: page }) => {
    await openPanel(api, page, "PdfPanel");
    await expect(reviewItem(page).locator("[data-review-count]")).toHaveText("3");
    await expect(panel(page).locator("[data-review-scope]")).toHaveCount(0);

    // Both typeset files' comments as cards, the notes file's pinned as not in the PDF.
    const cards = panel(page).locator("[data-review-cards] [data-margin-card]");
    await expect(cards).toHaveCount(2, { timeout: 20_000 });
    await expect(panel(page).locator("[data-review-pinned]")).toContainText("Not in the PDF (1)");
    // The first card sits level with its passage in the PDF (the panel is left of the PDF, not beside the line).
    const quokkas = cards.filter({ hasText: "About: Quokkas are s" });
    await expect.poll(async () => {
        const [card, words] = [await quokkas.boundingBox(), await pdfText(page, "Quokkas").boundingBox()];
        return card && words ? Math.abs(card.y - words.y) : Infinity;
    }, { timeout: 15_000 }).toBeLessThan(24);

    // No column beside the PDF.
    await expect(page.getByTestId("pdf-review-rail")).toHaveCount(0);

    // Opening a card marks the passage in the PDF and keeps the PDF layout (the source stays closed).
    const row = cards.filter({ hasText: "About: Wombats produ" });
    await row.click();
    await expect(row).toHaveAttribute("data-expanded", "true");
    await expect(page.getByTestId("pdf-pane").locator(".pdf-mark:not(.pdf-mark-item)").first()).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId("source-panel")).toHaveAttribute("data-state", "collapsed");

    // Show in source: the file opens beside the PDF; the panel shows that file's card (This file).
    await row.locator("[data-show-in-source]").click();
    await expect(page.getByRole("radiogroup", { name: "Layout" }).getByRole("radio", { name: "Both", exact: true })).toHaveAttribute("aria-checked", "true");
    await expect(page.getByTestId("editor-tabs").getByText("chapter.tex")).toBeVisible();
    await expect(panel(page).locator("[data-review-list]")).toHaveAttribute("data-review-mode", "editor");
    await expect(cards.filter({ hasText: "About: Wombats produ" })).toBeVisible();
    await expect(reviewItem(page).locator("[data-review-count]")).toHaveText("1"); // the badge counts what the panel shows
});

test("every listed item's passage is marked faintly in the PDF; hovering it marks the card, clicking it opens the card", async ({ api, authedPage: page }) => {
    await openPanel(api, page, "PdfItemMarks");
    const itemMarks = page.getByTestId("pdf-pane").locator(".pdf-mark-item");
    await expect(itemMarks).toHaveCount(2, { timeout: 20_000 }); // one line each; the notes file is not in the PDF
    const item = panel(page).locator("[data-review-item]").filter({ hasText: "About: Wombats produ" });

    const words = (await pdfText(page, "Wombats").boundingBox())!;
    await page.mouse.move(words.x + 10, words.y + words.height / 2);
    await expect(item).toHaveAttribute("data-hovered", "true");
    await expect(page.getByTestId("pdf-pane").locator(".pdf-mark-item[data-hovered]")).toHaveCount(1);

    await page.mouse.click(words.x + 10, words.y + words.height / 2);
    await expect(item).toHaveAttribute("data-expanded", "true");
    await expect(page.getByTestId("pdf-pane").locator(".pdf-mark:not(.pdf-mark-item)").first()).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId("source-panel")).toHaveAttribute("data-state", "collapsed");

    // Off the marks: no card is marked.
    await page.mouse.move(words.x + 10, words.y - 80);
    await expect(panel(page).locator("[data-hovered]")).toHaveCount(0);
});

test("a comment on a PDF selection is written in a popover at the selection, and the layout stays", async ({ api, authedPage: page }) => {
    await openPanel(api, page, "PdfPanelDraft");
    const words = (await pdfText(page, "Quokkas").boundingBox())!;
    await page.mouse.move(words.x + 1, words.y + words.height / 2);
    await page.mouse.down();
    await page.mouse.move(words.x + words.width - 2, words.y + words.height / 2, { steps: 8 });
    await page.mouse.up();
    await page.locator("[data-pdf-draft=comment]").click();

    const draft = page.locator("[data-draft-popover]");
    await expect(draft).toBeVisible({ timeout: 20_000 });
    await expect(panel(page).locator("[data-review-draft]")).toHaveCount(0);
    await expect(page.getByRole("radiogroup", { name: "Layout" }).getByRole("radio", { name: "PDF", exact: true })).toHaveAttribute("aria-checked", "true");
    await expect(page.getByTestId("source-panel")).toHaveAttribute("data-state", "collapsed");
    await expect(draft.locator("textarea")).toBeFocused();

    await page.keyboard.type("Which islands?");
    await page.keyboard.press("Control+Enter");
    await expect(draft).toHaveCount(0);
    await expect(panel(page).locator("[data-review-item]").filter({ hasText: "Which islands?" })).toBeVisible({ timeout: 10_000 });
    await expect(page.getByRole("radiogroup", { name: "Layout" }).getByRole("radio", { name: "PDF", exact: true })).toHaveAttribute("aria-checked", "true");
});

test("the word count opens from the Compile menu", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Words"), FILES);
    await openProject(page, id, "Quokkas");
    await page.getByRole("button", { name: "Compile options" }).click();
    await page.getByTestId("word-count-item").click();
    await expect(page.getByTestId("word-count")).toContainText("Words in text");
});
