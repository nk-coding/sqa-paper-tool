import fs from "node:fs";
import type { Page } from "@playwright/test";
import { test, expect, uniq, apiProject, apiClaimOn, apiUploadSource, railItem, settledBox, waitForEditor, SAMPLE_PDF } from "../fixtures";

test.describe.configure({ timeout: 180_000 });

const SENTENCE = "Attention alone is enough to translate well.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", SENTENCE, "\\end{document}", ""].join("\n");
const CODE = Array.from({ length: 40 }, (_, i) => `metric_${String(i + 1).padStart(3, "0")} = ${i + 1}`).join("\n") + "\n";
const PAPER = "11111111-1111-4111-8111-111111111111";
const SHOTS = process.env.E2E_SHOTS_DIR;
const item = (key: string, kind: string, label: string | null, text: string, page: number, rects: number[][]) =>
    ({ key, kind, label, text, locator: { page, rects } });

/** An analysed paper without the analysis (GROBID): its answers are given here, its PDF is the sample's. */
async function fakePaper(page: Page): Promise<void> {
    const now = new Date().toISOString();
    const row = {
        id: PAPER, ref: "arxiv:1706.03762", title: "Attention Is All You Need", authors: [{ name: "Ashish Vaswani" }], year: 2017, venue: null,
        doi: null, arxiv_id: "1706.03762", state: "ready", current_file_id: "f1", created_at: now, added_at: now, key: "vaswani2017", confidential: false,
    };
    await page.route(/\/api\/projects\/[^/]+\/papers(\?.*)?$/, (r) => r.fulfill({ json: [row] }));
    await page.route(`**/papers/${PAPER}/structure`, (r) => r.fulfill({
        json: { paper_id: PAPER, ref: row.ref, file_id: "f1", outline: [], tables: [], equations: [], references: [],
            figures: [item("fig:1", "figure", "Figure 1", "The Transformer - model architecture.", 3, [[190, 70, 420, 395]])] },
    }));
    await page.route(`**/papers/${PAPER}/search?*`, (r) => r.fulfill({
        json: { hits: [item("s:9", "sentence", null, "We propose a new simple network architecture, the Transformer.", 1, [[143, 430, 470, 455]])] },
    }));
    await page.route(`**/papers/${PAPER}/pdf*`, (r) => r.fulfill({ contentType: "application/pdf", body: fs.readFileSync(SAMPLE_PDF) }));
}

test("a claim card's Add evidence opens a large dialog: a paper's item is marked in its PDF, a source's lines are selected in its viewer", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Evidence dialog"), { "main.tex": MAIN });
    const claimId = await apiClaimOn(api, id, "main.tex", SENTENCE);
    const source = await apiUploadSource(api, id, "eval.py", CODE);
    await fakePaper(page);
    await page.goto(`/p/${id}/files`);
    await waitForEditor(page, SENTENCE);
    await railItem(page, "review").click();
    await expect(page.locator("[data-review-panel]")).toBeVisible();
    await page.locator(".annot-claim").first().click({ modifiers: ["ControlOrMeta"] }); // opens the claim's card
    const card = page.locator(`[data-review-item="${claimId}"]`);
    const dialog = page.locator("[data-evidence-dialog]");
    const open = async () => {
        await card.locator("[data-claim-add-evidence]").click();
        await expect(dialog).toBeVisible();
    };

    // Papers: most of the window, the claim's sentence above, the item marked in the PDF.
    await open();
    await expect(dialog.locator("[data-evidence-quote]")).toHaveText(SENTENCE);
    await expect(dialog.locator("[data-picker-search]")).toBeFocused();
    const box = await settledBox(dialog);
    expect(box.width).toBeGreaterThan(1200);
    expect(box.height).toBeGreaterThan(750);
    await dialog.locator(`[data-pick-paper="${PAPER}"]`).click();
    await expect(dialog.locator("[data-picker-preview] canvas").first()).toBeVisible({ timeout: 60_000 });
    await expect(dialog.locator("[data-picker-search]")).toBeFocused();
    expect((await settledBox(dialog.locator("[data-picker-preview]"))).width).toBeGreaterThan(750);
    await dialog.locator("[data-pick-item='fig:1']").click();
    await expect(dialog.locator("[data-picker-preview] [data-page='3']").first()).toBeInViewport({ timeout: 20_000 });
    if (SHOTS) await page.waitForTimeout(800).then(() => page.screenshot({ path: `${SHOTS}/evidence-paper.png` }));
    await dialog.locator("[data-picker-search]").fill("simple network");
    await dialog.locator("[data-pick-item='s:9']").click();
    const sent = page.waitForRequest((r) => r.method() === "POST" && r.url().includes(`/claims/${claimId}/evidence`));
    await dialog.locator("[data-pick-attach]").click();
    expect((await sent).postDataJSON()).toMatchObject({ paper: "arxiv:1706.03762", item_key: "s:9" });
    await expect(dialog).toBeHidden();

    // Sources: lines selected in the viewer, linked for real.
    await open();
    await dialog.locator("[data-picker-tab='sources']").click();
    await dialog.locator(`[data-pick-source="${source.key}"]`).click();
    const line = (text: string) => dialog.locator(".view-line", { hasText: text });
    await expect(line("metric_003")).toBeVisible({ timeout: 30_000 });
    const [from, to] = [await settledBox(line("metric_003")), await settledBox(line("metric_005"))];
    await page.mouse.move(from.x + 4, from.y + from.height / 2);
    await page.mouse.down();
    await page.mouse.move(to.x + 60, to.y + to.height / 2, { steps: 6 });
    await page.mouse.up();
    await expect(dialog.locator("[data-pick-selector]")).toHaveText("L3-L5");
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/evidence-source.png` });
    await dialog.locator("[data-pick-attach]").click();
    await expect(dialog).toBeHidden();
    await expect(card).toContainText("eval.py", { timeout: 30_000 });

    // Key A in the Claims area opens the same dialog; Escape closes it and leaves the claim as it is.
    await page.goto(`/p/${id}/claims`);
    await expect(page.locator("[data-verify-current]")).toBeVisible({ timeout: 30_000 });
    await page.keyboard.press("a");
    await expect(dialog.locator("[data-evidence-quote]")).toHaveText(SENTENCE);
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
});
