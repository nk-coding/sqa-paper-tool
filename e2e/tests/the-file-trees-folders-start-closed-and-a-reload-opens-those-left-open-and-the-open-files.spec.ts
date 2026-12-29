import { test, expect, uniq, apiProject, waitForEditor } from "../fixtures";

test.describe.configure({ timeout: 120_000 });

test("folders start closed, and a reload brings back the ones left open and the open file's", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Folders"), {
        "main.tex": "\\documentclass{article}\n\\begin{document}\nThe paper.\n\\end{document}\n",
        "sections/intro.tex": "Introduction text.\n", "notes/todo.tex": "Things to do.\n", "old/draft.tex": "A draft.\n",
    });
    const row = (name: string) => page.getByRole("treeitem", { name });
    const folders = async (sections: boolean, notes: boolean, old: boolean) => {
        await expect(row("sections")).toHaveAttribute("aria-expanded", String(sections), { timeout: 30_000 });
        await expect(row("notes")).toHaveAttribute("aria-expanded", String(notes));
        await expect(row("old")).toHaveAttribute("aria-expanded", String(old));
    };
    await page.goto(`/p/${id}`);
    await waitForEditor(page, "The paper.");
    await folders(false, false, false);
    await row("sections").click();
    await row("notes").click();
    await row("intro.tex").click();
    await waitForEditor(page, "Introduction text.");
    await row("sections").click();
    await folders(false, true, false);
    await page.reload();
    await waitForEditor(page, "Introduction text.");
    await folders(true, true, false); // closed by hand, but the open file is in it
    await expect(row("todo.tex")).toBeVisible();
    await expect(row("intro.tex")).toBeVisible();
});

test("switching tabs opens the file's folders in the tree and scrolls to its row", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Tabs"), {
        "main.tex": "\\documentclass{article}\n\\begin{document}\nThe paper.\n\\end{document}\n",
        "sections/intro.tex": "Introduction text.\n",
        // Long enough that the rows below it are out of view while it is open.
        ...Object.fromEntries(Array.from({ length: 60 }, (_, i) => [`notes/n${i}.tex`, `Note ${i}.\n`])),
    });
    const row = (path: string) => page.locator(`[data-tree="row"][data-path="${path}"]`);
    const tab = (name: string) => page.getByRole("tab", { name });
    await page.goto(`/p/${id}`);
    await waitForEditor(page, "The paper.");
    await row("sections").click();
    await row("sections/intro.tex").click();
    await waitForEditor(page, "Introduction text.");
    await tab("main.tex").click();
    await waitForEditor(page, "The paper.");
    await row("sections").click();
    await row("notes").click();
    await row("notes").scrollIntoViewIfNeeded();
    await expect(row("sections/intro.tex")).toHaveCount(0);
    await expect(row("main.tex")).not.toBeInViewport();

    await tab("intro.tex").click();
    await expect(row("sections/intro.tex")).toBeInViewport();
    await expect(row("sections/intro.tex")).toHaveAttribute("aria-selected", "true");
    await tab("main.tex").click();
    await expect(row("main.tex")).toBeInViewport();
});
