import type { APIRequestContext, Page } from "@playwright/test";
import { test, expect, uniq, apiProject, openProject } from "../fixtures";

// Compiles through the dev compiler container (see start-backend.sh); the machine may be busy.
test.setTimeout(240_000);

const KEPT = "Quokkas are small marsupials that live on islands.";
const OLD = "Wombats produce cubic droppings.";
const NEW = "Wombats dig remarkably long burrows.";
const LAST = "Echidnas lay eggs although they are mammals.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", KEPT, "", OLD, "", LAST, "\\end{document}", ""].join("\n");

const pane = (page: Page) => page.getByTestId("pdf-pane");
const onPage = (page: Page, text: string) => pane(page).locator("[data-page='1'] span", { hasText: text }).first();
const bar = (page: Page) => page.getByTestId("pdf-preview-bar");

async function suggest(api: APIRequestContext, projectId: string, find: string, replacement: string): Promise<string> {
    const files: { id: string; path: string }[] = await (await api.get(`/api/projects/${projectId}/files`)).json();
    const start = MAIN.indexOf(find);
    const res = await api.post(`/api/projects/${projectId}/suggestions`, {
        data: { file_id: files.find((f) => f.path === "main.tex")!.id, start, end: start + find.length, replacement },
    });
    expect(res.ok(), `suggestion failed: ${res.status()} ${await res.text()}`).toBeTruthy();
    return (await res.json()).id;
}

test("the PDF with suggestions shows them applied and marked, leads to one that breaks it, and accepting changes only that one", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Preview"), { "main.tex": MAIN });
    const replaced = await suggest(api, id, OLD, NEW);
    const deleted = await suggest(api, id, " although they are mammals", "");
    await openProject(page, id, "Wombats");
    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(onPage(page, "cubic")).toBeVisible({ timeout: 150_000 });

    await pane(page).getByRole("radio", { name: "With suggestions" }).click();
    await expect(onPage(page, "remarkably long burrows")).toBeVisible({ timeout: 60_000 });
    await expect(onPage(page, "mammals")).toHaveCount(0);
    await expect(bar(page)).toContainText("2 suggestions applied");
    const mark = (key: string) => pane(page).locator(`.pdf-mark-item[data-mark-key="${key}"]`).first();
    await expect(mark(replaced)).toBeVisible({ timeout: 30_000 });
    await expect(mark(deleted)).toBeVisible();
    expect((await mark(deleted).boundingBox())!.width).toBeLessThan(16); // a bar, not the line around it
    await expect(page.locator(".monaco-editor .view-lines").first()).toContainText("cubic"); // the text itself stays

    await bar(page).locator("[data-preview-marks]").click();
    await expect(mark(replaced)).toHaveCount(0);
    await bar(page).locator("[data-preview-marks]").click();

    // A suggestion LaTeX stumbles over: the error names it, the page stays readable.
    const broken = await suggest(api, id, KEPT, "Quokkas \\undefinedmacro live on islands.");
    await expect(bar(page).locator("[data-preview-problem]")).toContainText("main.tex:3", { timeout: 60_000 });
    await bar(page).getByRole("button", { name: "Show the suggestion at this line" }).click();
    const panel = page.locator("[data-review-panel]");
    await expect(panel.locator(`[data-review-item="${broken}"]`)).toBeVisible();
    expect((await api.post(`/api/projects/${id}/suggestions/${broken}/reject`)).ok()).toBeTruthy();
    await expect(bar(page).locator("[data-preview-problem]")).toHaveCount(0, { timeout: 60_000 });

    // Accepting one leaves the other in the preview; the current PDF then shows the accepted one only.
    expect((await api.post(`/api/projects/${id}/suggestions/${replaced}/accept`)).ok()).toBeTruthy();
    await expect(bar(page)).toContainText("1 suggestion applied", { timeout: 60_000 });
    await pane(page).getByRole("radio", { name: "Current" }).click();
    await expect(bar(page)).toHaveCount(0);
    await expect(onPage(page, "remarkably long burrows")).toBeVisible({ timeout: 60_000 });
    await expect(onPage(page, "mammals")).toBeVisible();
});
