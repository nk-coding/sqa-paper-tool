import fs from "node:fs";
import { test, expect, uniq, apiProject, SAMPLE_PDF } from "../fixtures";
import { MAIN, sheet, tab } from "../mobile";

/** A 2 × 2 red PNG. */
const PNG = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEElEQVR4nGP4z8AARAwQCgAf7gP9i18U1AAAAABJRU5ErkJggg==",
    "base64",
);

const INTRO = "\\section{Intro} Hello. % x < y & <b>z</b>\n";

/**
 * ADR 7 §3 on a phone: Files (from More) is the project's tree — folders first, their files indented
 * below them, folders start closed and a tap opens or folds them — and every file opens: text read-only with line numbers and
 * coloured like the editor (Monaco's colorizer; markup in the text stays text), a PDF in the phone's
 * PDF viewer, an image as a picture.
 */
test("the files form a tree, and a PDF or an image opens in a viewer", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PhoneFiles"), { "main.tex": MAIN, "sections/intro.tex": INTRO });
    for (const [path, name, mimeType, buffer] of [
        ["figures/paper.pdf", "paper.pdf", "application/pdf", fs.readFileSync(SAMPLE_PDF)],
        ["figures/mark.png", "mark.png", "image/png", PNG],
    ] as const) {
        const res = await api.post(`/api/projects/${id}/files/upload`, { multipart: { file: { name, mimeType, buffer }, path } });
        expect(res.ok(), `upload failed: ${res.status()} ${await res.text()}`).toBeTruthy();
    }

    await page.goto(`/p/${id}`);
    await tab(page, "more").tap();
    await sheet(page).locator("[data-more=files]").tap();
    await expect(page).toHaveURL(new RegExp(`/p/${id}/files$`));

    const rows = page.locator("[data-mobile-files] [data-file-row]");
    await expect(rows).toHaveText([/figures/, /sections/, /main\.tex/]);
    await page.locator('[data-file-row="sections"]').tap();
    await page.locator('[data-file-row="figures"]').tap();
    await expect(rows).toHaveText([/figures/, /mark\.png/, /paper\.pdf/, /sections/, /intro\.tex/, /main\.tex/]);
    const folder = page.locator('[data-file-row="figures"]');
    await expect(folder).toHaveAttribute("aria-expanded", "true");
    await expect(page.locator('[data-file-row="figures/paper.pdf"]')).toHaveAttribute("data-depth", "1");
    await folder.tap();
    await expect(folder).toHaveAttribute("aria-expanded", "false");
    await expect(page.locator('[data-file-row="figures/paper.pdf"]')).toHaveCount(0);
    await folder.tap();

    await page.locator('[data-file-row="figures/paper.pdf"]').tap();
    await expect(page).toHaveURL(/path=figures(\/|%2F)paper\.pdf/);
    await expect(page.locator("[data-mobile-file-pdf] [data-page] canvas").first()).toBeVisible({ timeout: 30_000 });

    await page.locator("[data-mobile-back]").tap();
    await page.locator('[data-file-row="figures/mark.png"]').tap();
    const img = page.locator("[data-mobile-file-image] img");
    await expect(img).toBeVisible();
    await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBe(2);

    await page.locator("[data-mobile-back]").tap();
    await page.locator('[data-file-row="sections/intro.tex"]').tap();
    const text = page.locator("[data-file-text]");
    await expect(text).toContainText("Hello. % x < y & <b>z</b>");
    await expect(text.locator("b")).toHaveCount(0);
    await expect(text.locator("[class*=mtk]").first()).toBeVisible({ timeout: 15_000 });
    const colours = await text.locator("[class*=mtk]").evaluateAll((els) => new Set(els.map((e) => getComputedStyle(e).color)).size);
    expect(colours, "command, text and comment in different colours").toBeGreaterThanOrEqual(2);
});
