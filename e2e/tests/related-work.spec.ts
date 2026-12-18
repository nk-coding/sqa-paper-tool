import type { Page } from "@playwright/test";
import { test, expect, uniq, apiRelatedProject, railItem, SAMPLE_PDF } from "../fixtures";

test.describe.configure({ timeout: 300_000 });

/** Answers the reuse prompt with "Use it" when it comes (the paper is in the house already). */
async function useExistingIfAsked(page: Page): Promise<void> {
    const prompt = page.locator("[data-reuse-prompt]");
    const notice = page.locator("[data-add-notice]");
    await expect(prompt.or(notice.filter({ hasText: /Uploading|Added|Linked/ })).first()).toBeVisible({ timeout: 20_000 });
    if (await prompt.isVisible()) await prompt.getByRole("button", { name: "Use it" }).click();
}

test("a related-work-only project registers a paper by arXiv id; a second project adding it gets its own row and no hint of the first", async ({ api, authedPage: page }) => {
    // A new project without a manuscript: related work is its home, there are no files.
    const title = uniq("Related");
    await page.goto("/");
    await page.getByRole("button", { name: "New project" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByPlaceholder("Title").fill(title);
    await dialog.locator("[data-template='related']").click();
    await dialog.getByRole("button", { name: "Create" }).click();
    await expect(page).toHaveURL(/\/p\/[0-9a-f-]+\/related$/);
    await expect(railItem(page, "files")).toHaveCount(0);
    await expect(railItem(page, "related")).toHaveAttribute("aria-current", "page");

    // ONE list: the side panel adds and lists; the main area shows the overview, no second list or add bar.
    const list = page.locator("[data-related-sidebar]");
    const add = page.locator("[data-related-panel-add]");
    const main = page.getByTestId("project-main");
    await expect(main.locator("[data-related-overview]")).toBeVisible();
    await expect(main.locator("[data-add-paper], [data-paper]")).toHaveCount(0);

    // Register a paper by its arXiv id (an id no other spec uses): it waits for its PDF (upload inline).
    await add.getByRole("textbox").fill("arXiv:1512.03385");
    await add.getByRole("button", { name: "Add", exact: true }).click();
    const row = list.locator("[data-paper]", { hasText: /1512\.03385|Deep Residual/ });
    await expect(row).toBeVisible();
    await expect(row.locator("span[data-state]")).toHaveText("missing PDF");
    await expect(row.locator("[data-upload-pdf]")).toBeVisible();
    await expect(list.locator("[data-state-chip='missing']")).toHaveText("missing PDF 1");

    // Selecting it opens it in the main area.
    await row.getByRole("link").click();
    await expect(page).toHaveURL(/\/related\/[0-9a-f-]+$/);
    await expect(main.locator("[data-related-paper]")).toBeVisible();
    await expect(row.getByRole("link")).toHaveAttribute("aria-current", "page");

    const firstPaperId = page.url().match(/\/related\/([0-9a-f-]+)$/)![1];

    // Another project adds the same id: it gets a row of its own, and nothing tells it that another
    // project holds the paper (ADR 3 §2: each project owns its rows, no existence oracle).
    const other = await apiRelatedProject(api, uniq("Reuse"));
    await page.goto(`/p/${other.id}/related`);
    await add.getByRole("textbox").fill("arXiv:1512.03385");
    await add.getByRole("button", { name: "Add", exact: true }).click();
    await expect(list.locator("[data-paper]", { hasText: /1512\.03385|Deep Residual/ })).toBeVisible();
    await expect(page.locator("[data-reuse-prompt]")).toHaveCount(0);
    const papers: { id: string; source: string }[] = await (await api.get(`/api/projects/${other.id}/papers`)).json();
    expect(papers).toHaveLength(1);
    expect(papers[0].id).not.toBe(firstPaperId);
    expect(papers[0].source).not.toBe("reuse");
});

test("an uploaded PDF is analysed (GROBID), searchable and opens in the reader; the folded list comes back from the main area", async ({ api, authedPage: page }) => {
    const { id } = await apiRelatedProject(api, uniq("Upload"));
    await page.goto(`/p/${id}/related`);
    const list = page.locator("[data-related-sidebar]");
    const chooser = page.waitForEvent("filechooser");
    await page.locator("[data-related-panel-add]").getByRole("button", { name: "Upload PDFs" }).click();
    await (await chooser).setFiles(SAMPLE_PDF);
    await useExistingIfAsked(page);

    const row = list.locator("[data-paper]").first();
    await expect(row).toBeVisible({ timeout: 30_000 });
    await expect(row).toContainText(/Attention Is All You Need/, { timeout: 240_000 });
    await expect(row.locator("span[data-state]")).toHaveCount(0, { timeout: 240_000 }); // ready: no pill

    // The overview searches inside the project's papers; a hit opens the reader at its place.
    const search = page.locator("[data-related-search]");
    await expect(search).toBeEnabled();
    await search.fill("attention heads");
    await page.locator("[data-related-hits] button").first().click();
    await expect(page).toHaveURL(/\/related\/[0-9a-f-]+\?item=/);
    await expect(page.locator("canvas").first()).toBeVisible({ timeout: 20_000 });

    // VS Code behaviour: the active rail item toggles the side panel; the reader stays.
    await expect(page.getByTestId("side-panel")).toBeVisible();
    await railItem(page, "related").click();
    await expect(page.getByTestId("side-panel")).toBeHidden();
    await expect(page.locator("canvas").first()).toBeVisible();
    // With the list folded the reader's header offers it back; there is no link away to the overview.
    await expect(page.getByTestId("project-main").getByRole("link", { name: "Literature" })).toHaveCount(0);
    await page.locator("[data-related-paper] [data-show-list]").click();
    await expect(page.getByTestId("side-panel")).toBeVisible();
    await expect(page.locator("[data-show-list]")).toHaveCount(0);
});
