import type { APIRequestContext, Page } from "@playwright/test";
import { test, expect, uniq, apiProject, openProject } from "../fixtures";

/**
 * ADR 5, phase 1: in the PDF layout the review margin sits right of the PDF and lists the whole
 * document's items (every file the PDF is built from), each card level with its passage in the PDF;
 * items the PDF does not show are pinned as "Not in the PDF". Focusing a card marks its passage
 * without opening the source; *Show in source* opens it beside the PDF. Every card's passage is
 * marked faintly in the PDF: hovering it marks the card, clicking it focuses the card. A comment on
 * a PDF selection is written in the rail, the layout stays. The toggle sits in the top bar in every
 * layout; the word count is in the Compile menu.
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

const rail = (page: Page) => page.getByTestId("pdf-review-rail");
const pdfText = (page: Page, text: string) => page.getByTestId("pdf-pane").locator("[data-page] span", { hasText: text }).first();

/** A project with a comment in each of its three files, compiled, in the PDF layout with the rail on. */
async function openRail(api: APIRequestContext, page: Page, name: string) {
    const { id } = await apiProject(api, uniq(name), FILES);
    await comment(api, id, "main.tex", INTRO);
    await comment(api, id, "chapter.tex", CHAPTER);
    await comment(api, id, "notes.md", "echidnas");
    await openProject(page, id, "Quokkas");
    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 150_000 });
    await expect(pdfText(page, "Wombats")).toBeVisible({ timeout: 30_000 });

    await page.getByRole("radiogroup", { name: "Layout" }).getByRole("radio", { name: "PDF", exact: true }).click();
    const toggle = page.locator("[data-review-toggle]");
    await expect(toggle).toBeVisible();
    if ((await toggle.getAttribute("aria-pressed")) !== "true") await toggle.click();
    return toggle;
}

test("the PDF layout shows the whole document's review cards beside the PDF, level with their passages", async ({ api, authedPage: page }) => {
    const toggle = await openRail(api, page, "PdfRail");
    await expect(toggle.locator("[data-review-count]")).toHaveText("3");

    // Both files' comments as cards, the notes file's pinned as not in the PDF.
    const cards = rail(page).locator("[data-margin-card]");
    await expect(cards).toHaveCount(2);
    await expect(rail(page).getByText("Not in the PDF (1)")).toBeVisible();

    // A card sits level with its passage in the PDF (within a line), and stays so when the PDF scrolls.
    const card = cards.filter({ hasText: "About: Wombats produ" });
    const level = async () => Math.abs((await card.boundingBox())!.y - (await pdfText(page, "Wombats").boundingBox())!.y);
    await expect.poll(level, { timeout: 10_000 }).toBeLessThan(24);
    await page.getByTestId("pdf-pane").locator("[data-page='1']").hover();
    await page.mouse.wheel(0, 120);
    await expect.poll(level, { timeout: 10_000 }).toBeLessThan(24);

    // Focusing marks the passage in the PDF and keeps the PDF layout (the source stays closed).
    await card.click();
    await expect(page.getByTestId("pdf-pane").locator(".pdf-mark").first()).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId("source-panel")).toHaveAttribute("data-state", "collapsed");

    // Show in source: the file opens beside the PDF.
    await card.locator("[data-show-in-source]").click();
    await expect(page.getByRole("radiogroup", { name: "Layout" }).getByRole("radio", { name: "Both", exact: true })).toHaveAttribute("aria-checked", "true");
    await expect(page.getByTestId("editor-tabs").getByText("chapter.tex")).toBeVisible();
    await expect(toggle.locator("[data-review-count]")).toHaveText("1"); // the open file's now
});

test("every card's passage is marked faintly in the PDF; hovering it marks the card, clicking it focuses the card", async ({ api, authedPage: page }) => {
    await openRail(api, page, "PdfItemMarks");
    const itemMarks = page.getByTestId("pdf-pane").locator(".pdf-mark-item");
    await expect(itemMarks).toHaveCount(2, { timeout: 20_000 }); // one line each; the notes file is not in the PDF
    const card = rail(page).locator("[data-margin-card]").filter({ hasText: "About: Wombats produ" });

    const words = (await pdfText(page, "Wombats").boundingBox())!;
    await page.mouse.move(words.x + 10, words.y + words.height / 2);
    await expect(card).toHaveAttribute("data-hovered", "true");
    await expect(page.getByTestId("pdf-pane").locator(".pdf-mark-item[data-hovered]")).toHaveCount(1);

    await page.mouse.click(words.x + 10, words.y + words.height / 2);
    await expect(card).toHaveAttribute("data-focused", "true");
    await expect(page.getByTestId("pdf-pane").locator(".pdf-mark:not(.pdf-mark-item)").first()).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId("source-panel")).toHaveAttribute("data-state", "collapsed");

    // Off the marks: no card is marked.
    await page.mouse.move(words.x + 10, words.y - 80);
    await expect(rail(page).locator("[data-margin-card][data-hovered]")).toHaveCount(0);
});

test("a comment on a PDF selection is written in the rail beside the PDF, and the layout stays", async ({ api, authedPage: page }) => {
    await openRail(api, page, "PdfRailDraft");
    const words = (await pdfText(page, "Quokkas").boundingBox())!;
    await page.mouse.move(words.x + 1, words.y + words.height / 2);
    await page.mouse.down();
    await page.mouse.move(words.x + words.width - 2, words.y + words.height / 2, { steps: 8 });
    await page.mouse.up();
    await page.locator("[data-pdf-draft=comment]").click();

    const draft = rail(page).locator('[data-margin-card="draft"]');
    await expect(draft).toBeVisible({ timeout: 20_000 });
    await expect(page.getByRole("radiogroup", { name: "Layout" }).getByRole("radio", { name: "PDF", exact: true })).toHaveAttribute("aria-checked", "true");
    await expect(page.getByTestId("source-panel")).toHaveAttribute("data-state", "collapsed");
    // Level with the selection, the cursor in it.
    expect(Math.abs((await draft.boundingBox())!.y - words.y)).toBeLessThan(24);
    await expect(draft.locator("textarea")).toBeFocused();

    await page.keyboard.type("Which islands?");
    await page.keyboard.press("Control+Enter");
    await expect(draft).toHaveCount(0);
    await expect(rail(page).locator("[data-margin-card]").filter({ hasText: "Which islands?" })).toBeVisible({ timeout: 10_000 });
    await expect(page.getByRole("radiogroup", { name: "Layout" }).getByRole("radio", { name: "PDF", exact: true })).toHaveAttribute("aria-checked", "true");
});

test("the word count opens from the Compile menu", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Words"), FILES);
    await openProject(page, id, "Quokkas");
    await page.getByRole("button", { name: "Compile options" }).click();
    await page.getByTestId("word-count-item").click();
    await expect(page.getByTestId("word-count")).toContainText("Words in text");
});
