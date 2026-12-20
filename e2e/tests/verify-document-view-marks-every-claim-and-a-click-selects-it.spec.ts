import { test, expect, uniq, apiProject, apiClaimOn, openProject } from "../fixtures";

/**
 * ADR 9: Verify's "Document" view shows the whole compiled manuscript with every listed claim marked
 * in its state's colour and a legend naming them; text without a claim stays plain; clicking a mark
 * selects that claim in the queue.
 */
// Compiles through the dev compiler container (see start-backend.sh); the machine may be busy.
test.setTimeout(240_000);

const FIRST = "Quokkas are small marsupials that live on islands.";
const SECOND = "Wombats produce cubic droppings and dig long burrows.";
const PLAIN = "Echidnas lay eggs although they are mammals.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", FIRST, "", SECOND, "", PLAIN, "\\end{document}", ""].join("\n");

test("Verify's Document view marks every claim and a click on a mark selects it", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("VerifyDocument"), { "main.tex": MAIN });
    const first = await apiClaimOn(api, id, "main.tex", FIRST);
    const second = await apiClaimOn(api, id, "main.tex", SECOND);
    await openProject(page, id, "Quokkas");
    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 150_000 });

    await page.goto(`/p/${id}/verify?filter=all`);
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", first, { timeout: 60_000 });
    await page.locator("[data-verify-view-switch]").getByRole("radio", { name: "Document", exact: true }).click();
    await expect(page.locator("[data-verify-sentence]")).toHaveAttribute("data-verify-view", "document");

    const marks = page.locator("[data-verify-sentence-pdf] .pdf-mark-coverage");
    await expect(page.locator(`[data-verify-sentence-pdf] .pdf-mark-coverage[data-mark-key="${first}"]`).first()).toBeVisible({ timeout: 60_000 });
    await expect(page.locator(`[data-verify-sentence-pdf] .pdf-mark-coverage[data-mark-key="${second}"]`).first()).toBeVisible();
    const keys = new Set(await marks.evaluateAll((els) => els.map((e) => e.getAttribute("data-mark-key"))));
    expect([...keys].sort()).toEqual([first, second].sort());
    await expect(page.locator("[data-verify-document-legend] [data-legend-state=unverified]")).toContainText("2");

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
});
