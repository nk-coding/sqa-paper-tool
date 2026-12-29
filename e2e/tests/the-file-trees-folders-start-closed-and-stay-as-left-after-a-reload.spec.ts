import { test, expect, uniq, apiProject, waitForEditor } from "../fixtures";

test.describe.configure({ timeout: 120_000 });

test("folders start closed, and a reload brings back the ones left open and no others", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Folders"), {
        "main.tex": "\\documentclass{article}\n\\begin{document}\nThe paper.\n\\end{document}\n",
        "sections/intro.tex": "Introduction text.\n", "notes/todo.tex": "Things to do.\n",
    });
    const row = (name: string) => page.getByRole("treeitem", { name });
    const folders = async (sections: boolean, notes: boolean) => {
        await expect(row("sections")).toHaveAttribute("aria-expanded", String(sections), { timeout: 30_000 });
        await expect(row("notes")).toHaveAttribute("aria-expanded", String(notes));
    };
    await page.goto(`/p/${id}`);
    await waitForEditor(page, "The paper.");
    await folders(false, false);
    await row("sections").click();
    await row("notes").click();
    await row("intro.tex").click(); // the open file's folder may be closed too, and stays so
    await waitForEditor(page, "Introduction text.");
    await row("sections").click();
    await folders(false, true);
    await page.reload();
    await waitForEditor(page, "Introduction text.");
    await folders(false, true);
    await expect(row("todo.tex")).toBeVisible();
    await expect(row("intro.tex")).toHaveCount(0);
});
