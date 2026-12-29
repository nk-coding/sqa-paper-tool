import { test, expect, uniq, apiProject } from "../fixtures";

test.describe.configure({ timeout: 180_000 });

const doc = (title: string, body: string) => `\\documentclass{article}\n\\begin{document}\n${title}\n${body}\n\\end{document}\n`;

test("Compile builds the document the open file belongs to, and a pinned one whatever is open", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Open document"), {
        "main.tex": doc("The paper.", "\\input{intro}"),
        "poster.tex": doc("The poster.", "\\input{points}"),
        "intro.tex": "Introduction text.\n",
        "points.tex": "Poster points.\n",
    });
    const built: string[] = [];
    page.on("request", (r) => {
        if (r.method() === "POST" && r.url().endsWith(`/api/projects/${id}/compile`)) built.push(r.postDataJSON().main_path);
    });
    await page.goto(`/p/${id}`);
    const compile = page.getByRole("button", { name: "Compile", exact: true });
    const openAndCompile = async (file: string) => {
        await page.getByRole("treeitem", { name: file }).click();
        await expect(page.getByRole("tab", { name: file })).toHaveAttribute("aria-selected", "true");
        const n = built.length;
        await expect(compile).toBeEnabled({ timeout: 60_000 });
        await compile.click();
        await expect.poll(() => built.length, { timeout: 30_000 }).toBe(n + 1);
        return built.at(-1);
    };
    const pdf = page.getByTestId("pdf-panel");
    await expect(page.getByRole("treeitem", { name: "points.tex" })).toBeVisible({ timeout: 30_000 });
    expect(await openAndCompile("points.tex")).toBe("poster.tex");
    await expect(pdf.locator(".pdf-text-layer").first()).toContainText("The poster.", { timeout: 60_000 });
    expect(await openAndCompile("intro.tex")).toBe("main.tex");
    await expect(pdf.locator(".pdf-text-layer").first()).toContainText("The paper.", { timeout: 60_000 });
    expect(await openAndCompile("poster.tex")).toBe("poster.tex");

    // Pinned in the menu: the open file no longer matters, until "Open document" is picked again.
    const menu = page.getByRole("button", { name: "Compile options" });
    await menu.click();
    await expect(page.getByTestId("compile-open-path")).toHaveText("poster.tex");
    await page.getByTestId("compile-target").filter({ hasText: "main.tex" }).click();
    expect(await openAndCompile("points.tex")).toBe("main.tex");
    await menu.click();
    await page.getByTestId("compile-open-document").click();
    expect(await openAndCompile("points.tex")).toBe("poster.tex");
});
