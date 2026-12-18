import { test, expect } from "../fixtures";
import { sheet } from "../mobile";

/**
 * A bottom sheet swiped down far enough closes from where the finger let it go: it never jumps back up
 * before it leaves (ui/sheet). The focus it hands back to its trigger opens no tooltip: on a touch
 * screen a hint shows on a long press only, so nothing would ever put it away (ui/tooltip).
 */
test("a sheet swiped away leaves downwards and its trigger shows no hint", async ({ authedPage: page }) => {
    await page.goto("/");
    await page.locator("[data-mobile-account]").tap();
    const panel = sheet(page);
    await expect(panel).toBeVisible();
    await page.waitForTimeout(400); // the sheet has risen

    const grip = (await panel.locator("[data-sheet-grip]").boundingBox())!;
    const cdp = await page.context().newCDPSession(page);
    const touch = (type: string, y: number) =>
        cdp.send("Input.dispatchTouchEvent", { type, touchPoints: type === "touchEnd" ? [] : [{ x: grip.x + grip.width / 2, y }] });
    const y0 = grip.y + 10;
    await touch("touchStart", y0);
    for (let dy = 20; dy <= 220; dy += 20) await touch("touchMove", y0 + dy);
    const letGo = (await panel.boundingBox())!.y;

    // Every frame from the release until the sheet is gone: its top, which must never rise.
    await page.evaluate(() => {
        const tops: number[] = [];
        (window as unknown as { sheetTops: number[] }).sheetTops = tops;
        const frame = () => {
            const el = document.querySelector("[data-sheet]");
            if (!el) return;
            tops.push(el.getBoundingClientRect().top);
            requestAnimationFrame(frame);
        };
        requestAnimationFrame(frame);
    });
    await touch("touchEnd", y0 + 220);
    await expect(page.locator("[data-sheet]")).toHaveCount(0);
    const tops = await page.evaluate(() => (window as unknown as { sheetTops: number[] }).sheetTops);
    expect(tops.length).toBeGreaterThan(0);
    expect(Math.min(...tops)).toBeGreaterThanOrEqual(letGo - 1);

    await page.waitForTimeout(500); // a hint opened by the focus handed back would show by now
    await expect(page.getByRole("tooltip")).toHaveCount(0);
});
