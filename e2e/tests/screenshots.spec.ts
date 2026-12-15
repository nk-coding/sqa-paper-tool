import path from "node:path";
import { test, expect, readySamplePaper, uniq, apiProject, apiRelatedProject, railItem, expectEditorText } from "../fixtures";

/**
 * Design-review screenshots of the main pages. Runs only when SHOTS_DIR is set:
 *   SHOTS_DIR=/tmp/shots npx playwright test screenshots
 */
const SHOTS_DIR = process.env.SHOTS_DIR;

test.describe.configure({ timeout: 300_000 });
test.skip(!SHOTS_DIR, "SHOTS_DIR not set");

test("screenshots of projects, related work, reader, editor and project settings", async ({ api, authedPage: page }) => {
    const dir = SHOTS_DIR!;
    const related = await apiRelatedProject(api, uniq("Related"));
    const paper = await readySamplePaper(api, related.id);

    await page.goto("/");
    await expect(page.getByRole("button", { name: "New project" })).toBeVisible();
    await page.screenshot({ path: path.join(dir, "projects.png") });

    await page.goto(`/p/${related.id}/related`);
    await expect(page.locator("[data-related-sidebar] [data-paper]").first()).toBeVisible();
    await page.screenshot({ path: path.join(dir, "related-work.png") });

    await page.goto(`/p/${related.id}/related/${paper.id}`);
    await page.getByRole("tab", { name: /Figures/ }).click();
    await page.getByText(/Figure 1/).first().click();
    await expect(page.locator(".pdf-evidence").first()).toBeVisible({ timeout: 20_000 });
    await page.waitForTimeout(800);
    await page.screenshot({ path: path.join(dir, "paper-figure.png") });

    const writing = await apiProject(api, uniq("Article"), {}, "article");
    await page.goto(`/p/${writing.id}/files`);
    await expectEditorText(page, "documentclass", 20_000);
    await page.screenshot({ path: path.join(dir, "editor.png") });

    await railItem(page, "settings").click();
    const dialog = page.getByTestId("project-settings-dialog");
    await dialog.getByRole("tab", { name: "Agent tokens" }).click();
    await dialog.getByRole("button", { name: "New token" }).click();
    await dialog.getByLabel("Name", { exact: true }).fill(uniq("pi"));
    await dialog.getByRole("button", { name: "Create token" }).click();
    await expect(dialog.getByText("Copy the secret now")).toBeVisible();
    await page.screenshot({ path: path.join(dir, "project-settings.png"), fullPage: true });
});
