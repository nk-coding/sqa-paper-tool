import { test, expect, uniq, apiProject, projectFileText, editorContent, expectEditorText, openProject } from "../fixtures";

const MAIN = [
    "\\documentclass{article}",
    "\\begin{document}",
    "A wombat digs. Another wombat sleeps.",
    "The third wombat eats.",
    "\\input{chapter}",
    "\\end{document}",
    "",
].join("\n");
const CHAPTER = "\\section{Burrows}\nEvery wombat has a burrow.\n";

test("find counts matches in a file, project search spans files and replace all changes both", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Search"), { "main.tex": MAIN, "chapter.tex": CHAPTER });
    await openProject(page, id, "A wombat digs.");

    // In-file find (Ctrl+F, Monaco's find widget) counts the matches of the open file only.
    await editorContent(page).locator(".view-line").first().click();
    await page.keyboard.press("Control+f");
    const find = page.getByRole("textbox", { name: "Find", exact: true });
    await expect(find).toBeFocused();
    await find.fill("wombat");
    await expect(page.locator(".find-widget .matchesCount")).toHaveText(/^(\d of 3)$/);
    await page.keyboard.press("Escape");
    await expect(find).toBeHidden();

    // Project search (Ctrl+Shift+F) finds the word in both files.
    await editorContent(page).locator(".view-line").first().click();
    await page.keyboard.press("Control+Shift+F");
    const query = page.getByRole("textbox", { name: "Search in project" });
    await expect(query).toBeFocused();
    await query.fill("wombat");
    await query.press("Enter");
    await expect(page.getByText("4 results in 2 files")).toBeVisible();
    const results = page.getByRole("tree");
    await expect(results.getByRole("button", { name: /main\.tex/ })).toContainText("3");
    await expect(results.getByRole("button", { name: /chapter\.tex/ })).toContainText("1");

    // Replace all, after a confirmation, changes both files.
    await page.getByRole("button", { name: "Toggle replace" }).first().click();
    await page.getByRole("textbox", { name: "Replace", exact: true }).fill("koala");
    await page.getByRole("button", { name: "Replace all", exact: true }).click();
    const confirm = page.getByRole("alertdialog");
    await expect(confirm).toContainText("Replace 4 matches");
    await confirm.getByRole("button", { name: "Replace all" }).click();
    await expect(confirm).toBeHidden();

    await expect.poll(() => projectFileText(api, id, "main.tex")).toContain("The third koala eats.");
    const main = await projectFileText(api, id, "main.tex");
    expect(main).not.toContain("wombat");
    expect(main).toContain("A koala digs. Another koala sleeps.");
    await expect.poll(() => projectFileText(api, id, "chapter.tex")).toContain("Every koala has a burrow.");
    await expectEditorText(page, "A koala digs.");
});
