import { test, expect, uniq, apiProject } from "../fixtures";
import { MAIN, onScreenKeyboard, tab } from "../mobile";

/**
 * ADR 7 §1 on a phone: the bottom tab bar is slim (like Note's: about 48 px above the safe area, 20 px
 * icons) while every tab still takes a finger (44 px). Opening the Chat tab keeps it: the composer is
 * not focused on its own. Tapping the composer keeps it too as long as no on-screen keyboard comes up (a
 * desktop browser's phone emulation, a hardware keyboard: the owner's "the bar still disappears"); it
 * steps aside only while the keyboard takes its height off the screen, and comes back when it is gone.
 */
test("the tab bar is slim: about 48 px high with 20 px icons, every tab still 44 px", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PhoneBar"), { "main.tex": MAIN });
    await page.goto(`/p/${id}`);
    const bar = page.locator("[data-mobile-tabs]");
    await expect(bar).toBeVisible();

    const box = (await bar.boundingBox())!;
    expect(box.height, "bar height").toBeLessThanOrEqual(50);
    for (const id of ["pdf", "review", "literature", "chat", "more"]) {
        const t = (await tab(page, id).boundingBox())!;
        expect(Math.min(t.width, t.height), `${id} target`).toBeGreaterThanOrEqual(44);
        const icon = (await tab(page, id).locator("svg").first().boundingBox())!;
        expect(icon.width, `${id} icon`).toBeLessThanOrEqual(20);
    }
});

test("the tab bar stays while the chat opens and its composer is tapped, and steps aside only for the keyboard", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PhoneBarChat"), { "main.tex": MAIN });
    await page.goto(`/p/${id}`);
    const bar = page.locator("[data-mobile-tabs]");
    await expect(bar).toBeVisible();

    await tab(page, "chat").tap();
    await expect(page).toHaveURL(new RegExp(`/p/${id}/chat$`));
    const composer = page.locator("[data-chat-start] textarea");
    await expect(composer).toBeVisible();
    await page.waitForTimeout(500); // past the keyboard's settle time
    await expect(bar).toBeVisible();
    await expect(composer).not.toBeFocused();

    await composer.tap();
    await expect(composer).toBeFocused();
    await page.waitForTimeout(500);
    await expect(bar).toBeVisible();

    await onScreenKeyboard(page, true);
    await expect(bar).toBeHidden();
    await onScreenKeyboard(page, false);
    await expect(bar).toBeVisible();
    await expect(composer).toBeFocused();
});
