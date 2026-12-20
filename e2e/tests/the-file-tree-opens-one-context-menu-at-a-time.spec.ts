import { test, expect, uniq, apiProject } from "../fixtures";

/**
 * The file tree's context menus are exclusive (treeContext `openMenu`): with the empty area's menu
 * open, its trigger (the whole tree) keeps taking pointer events (reka), so a right-click on a file
 * used to open the file's menu beside it. Now the file's menu replaces it, and back again.
 */
test("the file tree opens one context menu at a time", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("TreeMenus"), { "main.tex": "\\documentclass{article}\n\\begin{document}\nHi.\n\\end{document}\n" });
    await page.goto(`/p/${id}/files`);
    const tree = page.getByTestId("file-tree");
    const file = page.locator('[data-tree="row"][data-path="main.tex"]');
    await expect(file).toBeVisible();
    const box = (await tree.boundingBox())!;
    const empty = { x: box.x + 40, y: box.y + box.height - 20 };
    const menus = page.getByRole("menu");
    const fileMenu = menus.filter({ has: page.getByRole("menuitem", { name: /Rename|Umbenennen/ }) });

    await page.mouse.click(empty.x, empty.y, { button: "right" });
    await expect(menus).toHaveCount(1);
    await expect(fileMenu).toHaveCount(0);

    await file.click({ button: "right" });
    await expect(fileMenu).toHaveCount(1);
    await expect(menus).toHaveCount(1);

    await page.mouse.click(empty.x, empty.y, { button: "right" });
    await expect(menus).toHaveCount(1);
    await expect(fileMenu).toHaveCount(0);
});
