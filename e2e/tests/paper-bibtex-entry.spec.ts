import path from "node:path";
import type { Page } from "@playwright/test";
import { test, expect, uniq, apiProject, projectFileText } from "../fixtures";

/** Screenshots for review when BIBSHOTS names a directory (not part of the assertions). */
async function shot(page: Page, name: string) {
    if (process.env.BIBSHOTS) await page.screenshot({ path: path.join(process.env.BIBSHOTS, `${name}.png`) });
}

/** Replace the dialog editor's text (insertText: no auto-closed braces). */
async function setEntry(page: Page, text: string) {
    const editor = page.locator("[data-paper-bibtex-editor] .monaco-editor");
    await editor.click();
    await page.keyboard.press("ControlOrMeta+A");
    await page.keyboard.insertText(text);
}

const ENTRY = (key: string) => `@inproceedings{${key},
  author = {Ashish Vaswani and Noam Shazeer},
  title = {{Attention} Is All You Need},
  booktitle = {Advances in Neural Information Processing Systems},
  year = {2017},
}`;

test("a paper's BibTeX entry is edited in its dialog, a cited key renamed together with its citations", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PaperBib"), {}, "article");
    const added = await (await api.post(`/api/projects/${id}/papers`, { data: { identifier: "arXiv:1706.03762" } })).json();
    await api.patch(`/api/projects/${id}/papers/${added.id}`, {
        data: { title: "Attention Is All You Need", authors: [{ name: "Ashish Vaswani" }], year: 2017, venue: "NeurIPS" },
    });
    const key: string = (await (await api.get(`/api/projects/${id}/papers/${added.id}/bibtex`)).json()).key;
    await api.post(`/api/projects/${id}/files`, { data: { path: "intro.tex", kind: "text", content: `Attention \\cite{${key}} works.\n` } });

    await page.goto(`/p/${id}/related/${added.id}`);
    // The first project page of a cold dev server keeps the main thread busy for a while.
    await page.locator("[data-paper-bibtex-open]").click({ timeout: 60_000 });
    const dialog = page.locator("[data-paper-bibtex]");
    await expect(dialog.locator(".view-lines")).toContainText(key);
    await expect(dialog.locator("[data-bibtex-state]")).toHaveText(/Generated/);
    await shot(page, "1-dialog-generated");

    await setEntry(page, `@inproceedings{${key}\n  title = {A},\n}`);
    await dialog.locator("[data-bibtex-save]").click();
    await expect(dialog.locator("[data-bibtex-error]")).toContainText("Line 2:");
    await shot(page, "2-parse-error");

    await setEntry(page, ENTRY("transformer2017"));
    await expect(dialog.locator("[data-bibtex-rename]")).toBeVisible();
    await expect(dialog.locator("[data-bibtex-save]")).toBeDisabled();
    await shot(page, "3-cited-key-rename");
    await dialog.locator("[data-bibtex-rename] button[role='checkbox']").click();
    await dialog.locator("[data-bibtex-save]").click();
    await expect(dialog.getByText("Citations renamed in intro.tex")).toBeVisible();
    await expect(dialog.locator("[data-bibtex-state]")).toHaveText(/Edited in this project/);
    expect(await projectFileText(api, id, "intro.tex")).toBe("Attention \\cite{transformer2017} works.\n");
    expect(await projectFileText(api, id, "sqa-refs.bib")).toContain("title = {{Attention} Is All You Need}");
    await shot(page, "4-saved-edited");

    await dialog.locator("[data-bibtex-reset]").click();
    await expect(dialog.locator("[data-bibtex-state]")).toHaveText(/Generated/);
    await expect(dialog.locator(".view-lines")).toContainText("transformer2017");
    await page.keyboard.press("Escape");

    // The row's "…" menu (no hover actions) offers the entry; choosing it opens the dialog.
    const row = page.locator(`[data-paper='${added.id}']`);
    await row.locator("[data-row-menu]").click();
    await expect(page.locator("[role=menu] [data-row-bibtex]")).toBeVisible();
    await shot(page, "5-row-action");
    await page.locator("[role=menu] [data-row-bibtex]").click();
    await expect(page.locator("[data-paper-bibtex]")).toBeVisible();
    await page.keyboard.press("Escape");
});

test("a paper cited through the user's own .bib shows that entry read-only and opens the file there", async ({ api, authedPage: page }) => {
    const own = "% my references\n\n@article{devlin2019bert,\n  title = {BERT},\n  eprint = {1810.04805},\n}\n";
    const { id } = await apiProject(api, uniq("UserBib"), { "refs/own.bib": own }, "article");
    const added = await (await api.post(`/api/projects/${id}/papers`, { data: { identifier: "arXiv:1810.04805" } })).json();

    await page.goto(`/p/${id}/related/${added.id}`);
    await page.locator("[data-paper-bibtex-open]").click();
    const dialog = page.locator("[data-paper-bibtex]");
    await expect(dialog.getByText("Defined in refs/own.bib (line 3)")).toBeVisible();
    await expect(dialog.locator("[data-bibtex-save]")).toHaveCount(0);
    await shot(page, "6-user-bib-read-only");
    await dialog.locator("[data-bibtex-open-file]").click();
    await expect(page.locator("[data-testid='code-editor']:visible .view-lines")).toContainText("devlin2019bert");
    await shot(page, "7-user-bib-opened");
});
