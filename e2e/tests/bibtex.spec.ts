import { test, expect, uniq, apiRelatedProject } from "../fixtures";

const BIB = `
@inproceedings{vaswani2017attention,
  title = {Attention Is All You Need},
  author = {Vaswani, Ashish and Shazeer, Noam},
  year = {2017},
  eprint = {1706.03762},
  archivePrefix = {arXiv}
}
@article{kingma2014adam,
  title = {Adam: A Method for Stochastic Optimization},
  author = {Kingma, Diederik P. and Ba, Jimmy},
  year = {2014},
  doi = {10.48550/arXiv.1412.6980}
}
`;

test("a BibTeX import into related work previews every entry before anything is created", async ({ api, authedPage: page }) => {
    const { id } = await apiRelatedProject(api, uniq("Bib"));

    await page.goto(`/p/${id}/related`);
    // The side panel's add bar (first project page of a cold dev server may take a while).
    const add = page.locator("[data-related-panel-add]");
    await expect(add).toBeVisible({ timeout: 30_000 });
    await add.getByRole("button", { name: "Import BibTeX" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.locator("textarea").fill(BIB);
    await dialog.getByRole("button", { name: "Preview" }).click();

    await expect(dialog.getByText("vaswani2017attention")).toBeVisible();
    await expect(dialog.getByText("kingma2014adam")).toBeVisible();
    await expect(dialog.getByRole("button", { name: /Import 2 entries/ })).toBeVisible();

    // Preview alone creates nothing.
    const papers = await (await api.get(`/api/projects/${id}/papers`)).json();
    expect(papers).toHaveLength(0);

    await dialog.getByRole("button", { name: /Import 2 entries/ }).click();
    await expect(dialog).toBeHidden();
    await expect(page.locator("[data-add-notice]")).toHaveText("2 entries imported.");
    // A new store paper takes the entry's title. The arXiv entry may instead link the store paper a
    // parallel spec is uploading (shared store, deduplicated by arXiv id), whose title is unknown
    // until its PDF is analysed: find that row by its key.
    const sidebar = page.locator("[data-related-sidebar]");
    await expect(sidebar.getByText(/Adam: A Method for Stochastic Optimization/)).toBeVisible();
    await expect(sidebar.getByText("vaswani2017attention")).toBeVisible();
    await expect.poll(async () => (await (await api.get(`/api/projects/${id}/papers`)).json()).length).toBe(2);
});
