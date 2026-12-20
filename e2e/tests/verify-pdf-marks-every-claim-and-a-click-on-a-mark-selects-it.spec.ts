import { test, expect, uniq, apiProject, apiClaimOn, openProject } from "../fixtures";

/**
 * ADR 9: Verify's PDF view, with "Mark all claims" on (the default), marks every listed claim in its
 * state's colour with a legend naming them; text without a claim stays plain; clicking a mark selects
 * that claim in the queue; switched off, only the current sentence is marked. The PDF ends in its column
 * on a band of the grey desk.
 */
// Compiles through the dev compiler container (see start-backend.sh); the machine may be busy.
test.setTimeout(240_000);

const FIRST = "Quokkas are small marsupials that live on islands.";
const SECOND = "Wombats produce cubic droppings and dig long burrows.";
const PLAIN = "Echidnas lay eggs although they are mammals.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", FIRST, "", SECOND, "", PLAIN, "\\end{document}", ""].join("\n");

test("Verify's PDF marks every claim and a click on a mark selects it", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("VerifyDocument"), { "main.tex": MAIN });
    const first = await apiClaimOn(api, id, "main.tex", FIRST);
    const second = await apiClaimOn(api, id, "main.tex", SECOND);
    await openProject(page, id, "Quokkas");
    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 150_000 });

    await page.goto(`/p/${id}/claims?filter=all`);
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", first, { timeout: 60_000 });
    await page.locator("[data-verify-view-switch]").getByRole("radio", { name: "PDF", exact: true }).click();
    await expect(page.locator("[data-verify-sentence]")).toHaveAttribute("data-verify-view", "pdf", { timeout: 60_000 });

    const marks = page.locator("[data-verify-sentence-pdf] .pdf-mark-coverage");
    await expect(page.locator(`[data-verify-sentence-pdf] .pdf-mark-coverage[data-mark-key="${first}"]`).first()).toBeVisible({ timeout: 60_000 });
    await expect(page.locator(`[data-verify-sentence-pdf] .pdf-mark-coverage[data-mark-key="${second}"]`).first()).toBeVisible();
    const keys = new Set(await marks.evaluateAll((els) => els.map((e) => e.getAttribute("data-mark-key"))));
    expect([...keys].sort()).toEqual([first, second].sort());
    await expect(page.locator("[data-verify-document-legend] [data-legend-state=unverified]")).toContainText("2");

    // The PDF ends inside the column: a band of the grey desk below its window, as wide as a page gap.
    const framed = page.locator("[data-verify-sentence-pdf] [data-pdf-framed]");
    await expect(framed).toHaveCSS("padding-bottom", "12px");

    // The plain sentence has no mark: its words lie outside every mark's box.
    const plain = (await page.locator("[data-verify-sentence-pdf] [data-page] span", { hasText: "Echidnas" }).first().boundingBox())!;
    for (const box of await marks.evaluateAll((els) => els.map((e) => e.getBoundingClientRect().toJSON()))) {
        const overlaps = box.left < plain.x + plain.width && box.right > plain.x && box.top < plain.y + plain.height && box.bottom > plain.y;
        expect(overlaps).toBe(false);
    }

    const target = (await page.locator(`[data-verify-sentence-pdf] .pdf-mark-coverage[data-mark-key="${second}"]`).first().boundingBox())!;
    await page.mouse.click(target.x + target.width / 2, target.y + target.height / 2);
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", second);
    await expect(page.locator(`[data-verify-row="${second}"]`)).toHaveAttribute("aria-current", "true");

    // Switched off: only the current sentence keeps its mark.
    await page.locator("[data-verify-mark-all] [role=switch]").click();
    await expect(marks).toHaveCount(0);
    await expect(page.locator("[data-verify-sentence-pdf] .pdf-mark").first()).toBeVisible();
});
