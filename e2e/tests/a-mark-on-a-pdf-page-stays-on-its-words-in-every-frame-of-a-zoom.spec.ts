import { test, expect, readySamplePaper, uniq, apiRelatedProject } from "../fixtures";

/**
 * Zooming scales the page's last raster until a crisp one lands, and the marks drawn on it go along in
 * every frame: a new raster lands before its text layer, so marks painted for the old raster are
 * scaled onto the new one until they are repainted (PdfPage `markScale`) instead of lagging behind.
 */
test.describe.configure({ timeout: 300_000 });

test("a mark on a pdf page stays on its words in every frame of a zoom", async ({ api, authedPage: page }) => {
    const { id } = await apiRelatedProject(api, uniq("ZoomMarks"));
    const paper = await readySamplePaper(api, id);
    await page.goto(`/p/${id}/related/${paper.id}`);
    await page.getByRole("tab", { name: /Figures/ }).click();
    await page.getByText(/Figure 1/).first().click();
    const mark = page.locator(".pdf-evidence").first();
    await expect(mark).toBeVisible({ timeout: 20_000 });
    await page.waitForTimeout(800); // scrolled to the figure and settled

    // Every frame: where the mark sits on its page, as shares of the page's box.
    await page.evaluate(() => {
        const at: number[][] = [];
        const w = window as unknown as { markAt: number[][]; markStop: boolean };
        w.markAt = at;
        w.markStop = false;
        const frame = () => {
            if (w.markStop) return;
            const el = document.querySelector(".pdf-evidence");
            const pg = el?.closest("[data-page]");
            if (el && pg) {
                const m = el.getBoundingClientRect();
                const p = pg.getBoundingClientRect();
                at.push([(m.left - p.left) / p.width, (m.top - p.top) / p.height, m.width / p.width]);
            }
            requestAnimationFrame(frame);
        };
        requestAnimationFrame(frame);
    });
    const box = (await mark.boundingBox())!;
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.keyboard.down("Control");
    for (let i = 0; i < 12; i++) {
        await page.mouse.wheel(0, -60);
        await page.waitForTimeout(40);
    }
    await page.keyboard.up("Control");
    await page.waitForTimeout(800); // the last raster and its marks land
    const at = await page.evaluate(() => {
        const w = window as unknown as { markAt: number[][]; markStop: boolean };
        w.markStop = true;
        return w.markAt;
    });

    expect(at.length).toBeGreaterThan(10);
    const [first] = at;
    for (const [i, share] of at.entries()) {
        for (const k of [0, 1, 2]) expect(Math.abs(share[k] - first[k]), `frame ${i}, measure ${k}`).toBeLessThan(0.01);
    }
});
