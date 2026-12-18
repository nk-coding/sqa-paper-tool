import { test, expect, uniq, apiRelatedProject, readySamplePaper } from "../fixtures";
import { sheet } from "../mobile";

/**
 * ADR 7 §3/§5 on a phone: one chat across the screen; a task typed into the composer is sent with
 * its send button, the answer's cited sources follow as chips, a chip opens the evidence sheet, and
 * "Open in the reader" shows the cited passage in the Literature reader. The chats sit behind the top
 * bar's button.
 */
test.describe.configure({ timeout: 300_000 });

test("the agent gets a task on a phone, and a citation of its answer opens in a sheet", async ({ api, authedPage: page }) => {
    const { id } = await apiRelatedProject(api, uniq("PhoneChat"));
    const paper = await readySamplePaper(api, id);
    const chat = await (await api.post(`/api/projects/${id}/chats`, { data: { title: "Phone chat", paper_ids: [paper.id] } })).json();

    await page.goto(`/p/${id}/chat/${chat.id}`);
    const composer = page.getByPlaceholder(/Ask about the papers/);
    await composer.tap();
    await composer.fill("What does the paper propose?");
    await page.locator("[data-chat-send]").tap();

    const chip = page.locator("[data-dock-source]").first();
    await expect(chip).toBeVisible({ timeout: 60_000 });
    await chip.tap();
    const cite = sheet(page);
    await expect(cite.locator("[data-citation-sheet]")).toBeVisible();
    await cite.locator("[data-citation-read]").tap();
    await expect(page).toHaveURL(new RegExp(`/p/${id}/related/${paper.id}\\?item=`));
    await expect(page.locator("[data-paper-text]")).toBeVisible({ timeout: 30_000 });

    await page.goBack();
    await page.locator("[data-mobile-chats]").tap();
    await expect(sheet(page).locator("[data-row-main]").filter({ hasText: "Phone chat" })).toBeVisible();
});
