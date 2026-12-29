import { test, expect, uniq, apiProject } from "../fixtures";

test.describe.configure({ timeout: 180_000 });

const doc = (title: string, body: string) => `\\documentclass{article}\n\\begin{document}\n${title}\n${body}\n\\end{document}\n`;

test("Compile builds the document the open file belongs to, and the file tree marks the one in the PDF", async ({ api, authedPage: page }) => {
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
    /** The file tree's eye is on this document, and on no other. */
    const marked = async (file: string) => {
        await expect(page.getByRole("treeitem", { name: file }).getByTestId("shown-in-pdf")).toBeVisible({ timeout: 60_000 });
        await expect(page.getByTestId("shown-in-pdf")).toHaveCount(1);
    };
    await expect(page.getByRole("treeitem", { name: "points.tex" })).toBeVisible({ timeout: 30_000 });
    expect(await openAndCompile("points.tex")).toBe("poster.tex");
    await expect(pdf.locator(".pdf-text-layer").first()).toContainText("The poster.", { timeout: 60_000 });
    await marked("poster.tex");
    await page.getByRole("treeitem", { name: "intro.tex" }).click(); // opening alone moves neither PDF nor eye
    await expect(page.getByRole("tab", { name: "intro.tex" })).toHaveAttribute("aria-selected", "true");
    await marked("poster.tex");
    expect(await openAndCompile("intro.tex")).toBe("main.tex");
    await expect(pdf.locator(".pdf-text-layer").first()).toContainText("The paper.", { timeout: 60_000 });
    await marked("main.tex");
    expect(await openAndCompile("poster.tex")).toBe("poster.tex");

    // Picked in the menu: compiled and shown at once; the next click takes the open document again.
    await marked("poster.tex");
    await expect(compile).toBeEnabled({ timeout: 60_000 });
    await page.getByRole("button", { name: "Compile options" }).click();
    const targets = page.getByTestId("compile-target");
    await expect(targets).toHaveCount(2);
    const n = built.length;
    await targets.filter({ hasText: "main.tex" }).click();
    await expect.poll(() => built.slice(n), { timeout: 30_000 }).toEqual(["main.tex"]);
    await marked("main.tex");
    expect(await openAndCompile("points.tex")).toBe("poster.tex");
});
