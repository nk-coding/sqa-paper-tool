import { test, expect, readySamplePaper, uniq, apiRelatedProject } from "../fixtures";

test.describe.configure({ timeout: 300_000 });

test("an uploaded paper is analysed and its figures light up in the project's reader", async ({ api, authedPage: page }) => {
    const { id } = await apiRelatedProject(api, uniq("Reader"));
    const paper = await readySamplePaper(api, id);

    await page.goto(`/p/${id}/related/${paper.id}`);
    await page.getByRole("tab", { name: /Figures/ }).click();
    const figure = page.getByText(/Figure 1/).first();
    await expect(figure).toBeVisible();

    await figure.click();
    // The reader paints the item's locator rects as a highlight overlay on the page.
    await expect(page.locator(".pdf-evidence").first()).toBeVisible({ timeout: 20_000 });
});

test("a paper's structure lists tables and references", async ({ api, authedPage: page }) => {
    const { id } = await apiRelatedProject(api, uniq("Structure"));
    const paper = await readySamplePaper(api, id);
    const structure = await (await api.get(`/api/projects/${id}/papers/${paper.id}/structure`)).json();
    expect(structure.figures?.length ?? 0).toBeGreaterThan(0);
    expect(structure.tables?.length ?? 0).toBeGreaterThan(0);
    expect(structure.references?.length ?? 0).toBeGreaterThan(10);

    await page.goto(`/p/${id}/related/${paper.id}`);
    await page.getByRole("tab", { name: /References/ }).click();
    await expect(page.getByText(/Neural machine translation|Adam|LSTM/i).first()).toBeVisible();
});
