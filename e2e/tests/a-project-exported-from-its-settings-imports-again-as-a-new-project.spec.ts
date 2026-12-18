import fs from "node:fs";
import { test, expect, uniq, apiProject, projectFileText } from "../fixtures";

/**
 * ADR 8: the owner exports the whole project from its settings (a job, then the file), and the file
 * imported on the project list becomes a new project with the same text; the report says who came along.
 */
test("a project exported from its settings imports again as a new project", async ({ api, authedPage: page }, testInfo) => {
    const title = uniq("Exported");
    const text = "\\documentclass{article}\n\\begin{document}\nExported and imported again.\n\\end{document}\n";
    const { id } = await apiProject(api, title, { "main.tex": text });
    const thread = await api.post(`/api/projects/${id}/threads`, {
        data: { file_id: (await (await api.get(`/api/projects/${id}/files`)).json())[0].id, start: 0, end: 9, body: "Kept?" },
    });
    expect(thread.ok()).toBeTruthy();

    await page.goto(`/p/${id}?projectSettings=export`);
    const dialog = page.getByTestId("project-settings-dialog");
    const section = dialog.getByTestId("project-export");
    // The first visit of the project shell on a fresh e2e server compiles it: allow for that.
    await expect(section).toBeVisible({ timeout: 30_000 });
    await expect(section.locator("[data-export-confidential]")).toContainText("confidential papers");
    await section.getByRole("button", { name: "Export project" }).click();
    const download = section.getByRole("button", { name: "Download" });
    await expect(download).toBeVisible({ timeout: 30_000 });
    const [file] = await Promise.all([page.waitForEvent("download"), download.click()]);
    expect(file.suggestedFilename()).toMatch(/\.sqaproj\.zip$/);
    const saved = testInfo.outputPath(file.suggestedFilename());
    await file.saveAs(saved);
    expect(fs.statSync(saved).size).toBeGreaterThan(0);

    await page.goto("/");
    await page.getByRole("button", { name: "Import project" }).click();
    const importer = page.getByTestId("import-project-dialog");
    await importer.locator("[data-import-file]").setInputFiles(saved);
    const report = importer.locator("[data-import-report]");
    await expect(report).toContainText(`Imported as “${title}”`, { timeout: 30_000 });
    await expect(report).toContainText("This instance exported the archive");
    await importer.getByRole("button", { name: "Open project" }).click();
    await expect(page).toHaveURL(new RegExp(`/p/(?!${id})[0-9a-f-]{36}`));
    const newId = page.url().match(/\/p\/([0-9a-f-]{36})/)?.[1];
    expect(await projectFileText(api, newId!, "main.tex")).toBe(text);
    const threads = await (await api.get(`/api/projects/${newId}/threads`)).json();
    expect(threads.map((t: { comments: { body: string }[] }) => t.comments[0].body)).toEqual(["Kept?"]);
});
