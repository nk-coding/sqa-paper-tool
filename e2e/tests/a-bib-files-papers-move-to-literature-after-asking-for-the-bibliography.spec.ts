import path from "node:path";
import type { Page } from "@playwright/test";
import { test, expect, uniq, apiProject, projectFileText } from "../fixtures";

/** Screenshots for review when BIBSHOTS names a directory (not part of the assertions). */
async function shot(page: Page, name: string) {
    if (process.env.BIBSHOTS) await page.screenshot({ path: path.join(process.env.BIBSHOTS, `${name}.png`) });
}

const BIB = `@article{vaswani2017,
  title = {Attention Is All You Need},
  author = {Vaswani, Ashish},
  year = {2017},
}

@online{site,
  title = {A project website},
  url = {https://example.org},
}
`;
const PAPER = "\\documentclass{article}\n\\begin{document}\nA \\cite{vaswani2017} B \\cite{site}.\n\\bibliography{refs}\n\\end{document}\n";

test("a .bib file's papers move to Literature, and the bibliography changes only after a yes", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("MoveBib"), { "refs.bib": BIB, "paper.tex": PAPER });
    await page.goto(`/p/${id}/files`);
    const dialog = page.locator("[data-move-bib]");
    const openMove = async () => {
        await page.locator("[data-tree='row'][data-path='refs.bib']").click({ button: "right", timeout: 60_000 });
        await page.locator("[data-tree-move-bib]").click();
        await expect(dialog.locator("[data-bibtex-row='vaswani2017']")).toBeVisible();
    };

    await openMove();
    await expect(dialog.locator("[data-bibtex-row='site'] [role=checkbox]")).not.toBeChecked();
    await expect(dialog.locator("[data-move-bib-run]")).toBeDisabled();
    await shot(page, "8-move-asks");
    await dialog.locator("[data-move-bib-copy]").click();
    await dialog.locator("[data-move-bib-run]").click();
    await expect(dialog.locator("[data-move-bib-result]")).toContainText("refs.bib was not changed.");
    expect(await projectFileText(api, id, "paper.tex")).toBe(PAPER);
    await page.keyboard.press("Escape");

    await openMove();
    await dialog.locator("[data-move-bib-add]").click();
    await dialog.locator("[data-move-bib-run]").click();
    await expect(dialog.locator("[data-move-bib-result]")).toContainText("1 entry was taken out of refs.bib.");
    await shot(page, "9-moved");
    expect(await projectFileText(api, id, "paper.tex")).toContain("\\bibliography{sqa-refs,refs}");
    expect(await projectFileText(api, id, "refs.bib")).not.toContain("vaswani2017");
    expect(await projectFileText(api, id, "sqa-refs.bib")).toContain("@article{vaswani2017,");
});
