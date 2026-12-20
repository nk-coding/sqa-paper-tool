import { test, expect, uniq, apiProject } from "../fixtures";

/**
 * A paper opened from the Literature list replaces the overview and its tabs; "Overview" in the paper's
 * bar leads back to them. The overview's tabs are Search in papers and References: claims have an area
 * of their own (the rail's Claims).
 */
test("a selected paper leads back to the Literature overview", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PaperBack"), { "main.tex": "\\documentclass{article}\n\\begin{document}\nHi.\n\\end{document}\n" });
    const added = await (await api.post(`/api/projects/${id}/papers`, { data: { identifier: "arXiv:1706.03762" } })).json();

    await page.goto(`/p/${id}/related/${added.id}`);
    // The first project page of a cold dev server keeps the main thread busy for a while.
    await page.locator("[data-paper-overview]").click({ timeout: 60_000 });
    await expect(page).toHaveURL(new RegExp(`/p/${id}/related$`));
    const tabs = page.locator("[data-related-work] [role=tablist]");
    await expect(tabs.getByRole("tab")).toHaveText(["Search in papers", "References"]);
});
