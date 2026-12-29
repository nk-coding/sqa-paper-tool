import type { APIRequestContext, Page } from "@playwright/test";
import { test, expect, uniq, apiProject, apiClaimOn, railItem, settledBox, sourceAddress } from "../fixtures";

test.describe.configure({ timeout: 180_000 });

const SENTENCE = "Precision on the held-out split stays above the baseline.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", SENTENCE, "\\end{document}", ""].join("\n");
const pad = (n: number) => String(n).padStart(3, "0");
/** 60 distinct lines; the claim cites lines 40–42, below the first screen of a small pane. */
const CODE = Array.from({ length: 60 }, (_, i) => `metric_${pad(i + 1)} = ${i + 1}  # value ${i + 1}`).join("\n") + "\n";
/** v2: two lines inserted above (the span moves to L42-L44) and a cited value changed (the claim is changed). */
const CODE_V2 = "# header A\n# header B\n" + CODE.replace("metric_041 = 41 ", "metric_041 = 4100 ");
/** Server decisions (follow, review state) on a loaded test machine. */
const SLOW = { timeout: 30_000 };

const sourceLine = (scope: Page | ReturnType<Page["locator"]>, text: string) => scope.locator(".view-line", { hasText: text });

async function claimOf(api: APIRequestContext, projectId: string, claimId: string) {
    const claims: { id: string; fingerprint: string; review: { status: string }; evidence: Record<string, unknown>[] }[] =
        await (await api.get(`/api/projects/${projectId}/claims`)).json();
    return claims.find((c) => c.id === claimId)!;
}

/** Drags over the text from the start of the line holding `from` to the end of the line holding `to`. */
async function dragLines(page: Page, from: string, to: string): Promise<void> {
    const a = await settledBox(sourceLine(page.locator("[data-source-view]"), from));
    const b = await settledBox(sourceLine(page.locator("[data-source-view]"), to));
    await page.mouse.move(a.x + 4, a.y + a.height / 2);
    await page.mouse.down();
    await page.mouse.move(b.x + 120, b.y + b.height / 2, { steps: 8 });
    await page.mouse.up();
}

test("lines of an uploaded code file link to a claim, Verify shows them, and a changed version shows Diff | Now", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Sources code"), { "main.tex": MAIN });
    const claimId = await apiClaimOn(api, id, "main.tex", SENTENCE);

    // Upload through the Sources panel's add menu; the new source opens in the main area.
    await page.goto(`/p/${id}/sources`);
    const panel = page.locator("[data-sources-panel]");
    await expect(panel).toBeVisible({ timeout: 30_000 });
    await panel.locator("[data-add-source]").click();
    const chooser = page.waitForEvent("filechooser");
    await page.locator("[data-add-source-upload]").click();
    await (await chooser).setFiles({ name: "eval.py", mimeType: "text/x-python", buffer: Buffer.from(CODE) });
    await expect(page).toHaveURL(/\/sources\/[^/?]+/, SLOW);
    const key = decodeURIComponent(/\/sources\/([^/?]+)/.exec(page.url())![1]);
    await expect(panel.locator(`[data-source="${key}"]`)).toContainText("eval.py");
    await expect(page.locator("[data-source-view] [data-source-name]")).toHaveText("eval.py");
    await expect(sourceLine(page, "metric_001")).toBeVisible({ timeout: 30_000 }); // Monaco, cold
    await expect(page.locator("[data-source-selection-hint]")).toBeVisible();

    // Walk down with the keyboard (a caret selects nothing), then drag over lines 40–42.
    await sourceLine(page, "metric_001").click();
    for (let i = 0; i < 41; i++) await page.keyboard.press("ArrowDown");
    await expect(sourceLine(page, "metric_042")).toBeInViewport();
    await expect(sourceLine(page, "metric_040")).toBeInViewport();
    await dragLines(page, "metric_040", "metric_042");
    await expect(sourceAddress(page)).toHaveText(new RegExp(`^src:${key}@[0-9a-f]{12}#L40-L42$`));
    await expect(page).toHaveURL(/sel=L40-L42/);

    // Link to claim… lists the project's claims; choosing ours attaches the span.
    await page.locator("[data-source-link-claim]").click();
    const popover = page.locator("[data-link-claim]");
    await expect(popover).toContainText(SENTENCE.slice(0, 30));
    await popover.locator(`[data-link-claim-row="${claimId}"]`).click();
    await expect(popover).toHaveCount(0);
    await expect.poll(async () => (await claimOf(api, id, claimId)).evidence.map((e) => [e.type, e.source_key, e.selector]), SLOW)
        .toEqual([["source", key, "L40-L42"]]);
    // The view lists the cited span; the panel row counts the claim.
    await expect(page.locator("[data-source-view] [data-cited-span='L40-L42']")).toBeVisible(SLOW);
    await expect(panel.locator(`[data-source="${key}"]`)).toContainText("1 claim", SLOW);

    // Verify: the source evidence opens in the code viewer, scrolled to and marking the cited lines.
    await railItem(page, "verify").click();
    await expect(page.locator("[data-verify-view='']")).toBeVisible({ timeout: 30_000 });
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", claimId, SLOW);
    const row = page.locator(`[data-verify-evidence-row^="src:${key}@"]`);
    await expect(row).toContainText("eval.py");
    await expect(row).toContainText("L40-L42 · v1");
    const pane = page.locator("[data-verify-source]");
    await expect(pane.locator("[data-source-stage='code'] [data-source-viewer='text']")).toBeVisible();
    await expect(sourceLine(pane, "metric_041")).toBeInViewport({ timeout: 30_000 });
    await expect(pane.locator(".view-overlays .src-cited-line")).toHaveCount(3);
    await expect(sourceLine(pane, "metric_001")).not.toBeInViewport(); // scrolled to the span, not the top
    await expect(pane.locator("[data-verify-source-diff]")).toHaveCount(0); // nothing changed yet

    // Someone verifies the claim; then a new version changes a cited line (and shifts the span down).
    const { fingerprint } = await claimOf(api, id, claimId); // a verification names what the person saw
    expect((await api.put(`/api/projects/${id}/claims/${claimId}/review`, { data: { state: "verified", fingerprint } })).ok()).toBeTruthy();
    await page.goto(`/p/${id}/sources/${encodeURIComponent(key)}`);
    const sourceRow = page.locator(`[data-sources-panel] [data-source="${key}"]`);
    await sourceRow.hover();
    const again = page.waitForEvent("filechooser");
    await sourceRow.locator("[data-source-new-version]").click();
    await (await again).setFiles({ name: "eval.py", mimeType: "text/x-python", buffer: Buffer.from(CODE_V2) });
    await page.locator("[data-source-view] [data-source-name]").hover(); // a hovered row shows its actions over the pills
    await expect(sourceRow.locator("[data-source-pill='changed']")).toBeVisible(SLOW);
    await expect.poll(async () => {
        const c = await claimOf(api, id, claimId);
        return [c.review.status, c.evidence[0].selector, c.evidence[0].prev_selector, c.evidence[0].version_seq];
    }, SLOW).toEqual(["changed", "L42-L44", "L40-L42", 2]);

    // Verify (filter: changed): the pane shows the diff, the old span amber, the new one blue; Now = v2.
    await page.goto(`/p/${id}/claims`);
    await page.locator("[data-verify-filter-select]").click();
    await page.locator("[data-verify-filter='changed']").click();
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", claimId, SLOW);
    await expect(page.locator(`[data-verify-evidence-row^="src:${key}@"]`)).toContainText("changed");
    const switcher = pane.locator("[data-verify-source-diff]");
    await expect(switcher.getByRole("radio", { name: "Diff" })).toHaveAttribute("aria-checked", "true");
    const diff = pane.locator("[data-source-diff]");
    await expect(diff).toBeVisible();
    await expect(diff.locator(".src-cited-line.src-prev").first()).toBeAttached({ timeout: 30_000 });
    // Both texts of the changed line (side by side, or inline in a narrow pane).
    await expect(sourceLine(diff.locator(".modified-in-monaco-diff-editor"), "metric_041 = 4100").first()).toBeVisible();
    await expect(sourceLine(diff, "metric_041 = 41 ").first()).toBeVisible();

    await switcher.getByRole("radio", { name: "Now" }).click();
    await expect(diff).toHaveCount(0);
    await expect(pane.locator("[data-source-viewer='text']")).toBeVisible();
    await expect(sourceLine(pane, "metric_041 = 4100")).toBeInViewport({ timeout: 30_000 });
    await expect(pane.locator(".view-overlays .src-cited-line")).toHaveCount(3);
    await expect(pane.locator(".src-prev")).toHaveCount(0);
});
