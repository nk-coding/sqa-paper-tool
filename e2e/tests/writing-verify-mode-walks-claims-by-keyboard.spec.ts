import type { APIRequestContext, Page } from "@playwright/test";
import { test, expect, uniq, apiProject, readySamplePaper, expectEditorText } from "../fixtures";

test.describe.configure({ timeout: 600_000 });

const FIRST = "The Transformer relies entirely on attention to draw global dependencies.";
const SECOND = "Recurrent models process tokens one after another.";
const THIRD = "Attention lets the model attend to all positions at once.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", FIRST, SECOND, THIRD, "\\end{document}", ""].join("\n");
const SHOTS = process.env.E2E_SHOTS_DIR;

/** Three claims on the three sentences, each with one evidence item from the sample paper. */
async function linkClaims(api: APIRequestContext, projectId: string, paperId: string): Promise<string[]> {
    const files: { id: string; path: string }[] = await (await api.get(`/api/projects/${projectId}/files`)).json();
    const main = files.find((f) => f.path === "main.tex")!;
    const hits: { key: string }[] = (await (await api.get(`/api/projects/${projectId}/papers/${paperId}/search`, { params: { q: "attention" } })).json()).hits;
    const ids: string[] = [];
    for (const [n, sentence] of [FIRST, SECOND, THIRD].entries()) {
        const start = MAIN.indexOf(sentence);
        const res = await api.post(`/api/projects/${projectId}/claims`, {
            data: { file_id: main.id, start, end: start + sentence.length, evidence: [{ paper: paperId, item_key: hits[n].key }] },
        });
        expect(res.ok(), `claim failed: ${res.status()} ${await res.text()}`).toBeTruthy();
        ids.push((await res.json()).id);
    }
    return ids;
}

const progress = (page: Page) => page.locator("[data-verify-progress]");
/** Decisions go through the server; a loaded test machine can take a while. */
const SLOW = { timeout: 30_000 };
const current = (page: Page) => page.locator("[data-verify-current]");

async function reviewOf(api: APIRequestContext, projectId: string): Promise<Record<string, string>> {
    const claims: { id: string; review: { status: string } }[] = await (await api.get(`/api/projects/${projectId}/claims`)).json();
    return Object.fromEntries(claims.map((c) => [c.id, c.review.status]));
}

test("Verify mode: V verifies, R rejects with a note, S skips; progress and inline marks follow", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Verify"), { "main.tex": MAIN });
    // Load the project shell while the paper is analysed (a cold dev server takes a while).
    await page.goto(`/p/${id}/claims`);
    await expect(page.locator("[data-verify-view='']")).toBeVisible({ timeout: 120_000 });
    const paper = await readySamplePaper(api, id);
    const [a, b, c] = await linkClaims(api, id, paper.id);

    await page.reload();
    await expect(progress(page)).toContainText("0 of 3 verified", { timeout: 60_000 });
    await expect(current(page)).toHaveAttribute("data-verify-id", a);
    await expect(page.locator("[data-verify-hit]").first()).toContainText("Transformer relies entirely");
    await expect(page.locator("[data-verify-evidence-row]")).toHaveCount(1);
    // The evidence page renders with the passage highlighted.
    await expect(page.locator("[data-verify-pdf] canvas").first()).toBeVisible({ timeout: 90_000 });
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/verify-mode-light.png` });

    await page.keyboard.press("v");
    await expect(progress(page)).toContainText("1 of 3 verified", SLOW);
    await expect(current(page)).toHaveAttribute("data-verify-id", b, SLOW);

    await page.keyboard.press("r");
    const note = page.locator("[data-review-note-input]");
    await expect(note).toBeFocused();
    await note.fill("This evidence is about attention, not recurrence.");
    await page.keyboard.press("Control+Enter");
    await expect(current(page)).toHaveAttribute("data-verify-id", c, SLOW);

    await page.keyboard.press("s"); // skip: wraps to the next open item, nothing recorded
    await expect.poll(() => reviewOf(api, id), SLOW).toEqual({ [a]: "verified", [b]: "rejected", [c]: "unverified" });
    await expect(progress(page)).toContainText("1 of 3 verified");

    await page.locator("[data-verify-filter-select]").click(); // the review state, above the queue
    await page.locator("[data-verify-filter='rejected']").click();
    await expect(current(page)).toHaveAttribute("data-verify-id", b);
    await expect(page.locator("[data-review-note]")).toContainText("not recurrence");

    // The editor marks each claim's line by its review state (icon + colour), with a hover.
    await page.goto(`/p/${id}/files`);
    await expectEditorText(page, "Transformer relies", 120_000); // Monaco, cold
    await expect(page.locator(".annot-vmark.is-verified")).toHaveCount(1, SLOW);
    await expect(page.locator(".annot-vmark.is-rejected")).toHaveCount(1);
    await expect(page.locator(".annot-vmark.is-unverified, .annot-vmark.is-disagrees")).toHaveCount(1);
    if (SHOTS) {
        await page.locator(".annot-vmark.is-rejected").hover();
        await expect(page.locator(".monaco-hover").filter({ hasText: "Rejected" }).first()).toBeVisible();
        await page.screenshot({ path: `${SHOTS}/verify-inline-markers-light.png` });
        await page.evaluate(() => localStorage.setItem("sqa-papers-theme", "dark"));
        await page.reload();
        await expectEditorText(page, "Transformer relies", 120_000); // Monaco, cold
        await page.locator(".annot-vmark.is-rejected").hover();
        await expect(page.locator(".monaco-hover").filter({ hasText: "Rejected" }).first()).toBeVisible();
        await page.screenshot({ path: `${SHOTS}/verify-inline-markers-dark.png` });
        await page.goto(`/p/${id}/claims`);
        await expect(progress(page)).toContainText("1 of 3 verified");
        await expect(page.locator("[data-verify-evidence-row]").first()).toBeVisible();
        await expect(page.locator("[data-verify-pdf] canvas").first()).toBeVisible({ timeout: 90_000 });
        await page.waitForTimeout(1000); // highlight after the jump
        await page.screenshot({ path: `${SHOTS}/verify-mode-dark.png` });
        await page.evaluate(() => localStorage.setItem("sqa-papers-theme", "light"));
    }
});
