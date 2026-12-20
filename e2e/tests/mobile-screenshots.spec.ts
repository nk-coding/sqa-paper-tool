import path from "node:path";
import { test, expect, readySamplePaper } from "../fixtures";
import { CLAIM_MAIN, INTRO, SECOND, apiClaimOnSample, apiComment, compiledProject, pdfWords, sheet, tab } from "../mobile";

/**
 * Design-review screenshots of the mobile shell (ADR 7) at 390 × 844. Runs only when SHOTS_DIR is set:
 *   SHOTS_DIR=/tmp/shots npx playwright test --project=phone mobile-screenshots
 */
const SHOTS_DIR = process.env.SHOTS_DIR;

test.describe.configure({ timeout: 300_000 });
test.skip(!SHOTS_DIR, "SHOTS_DIR not set");

test("screenshots of the PDF tab, a thread sheet and the Review tab", async ({ api, authedPage: page }) => {
    const shot = (name: string) => page.screenshot({ path: path.join(SHOTS_DIR!, `${name}.png`) });
    const { id } = await compiledProject(api, "Phone shots");
    await apiComment(api, id, "main.tex", INTRO, "Which islands exactly? Rottnest is the famous one.");
    await apiComment(api, id, "main.tex", SECOND, "Source for the cubic droppings?");

    await page.goto(`/p/${id}`);
    await expect(pdfWords(page, "Quokkas")).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(1500);
    await shot("pdf");

    await page.locator("[data-mobile-on-page]").tap();
    await expect(sheet(page)).toBeVisible();
    await page.waitForTimeout(400);
    await shot("pdf-page-items");
    await sheet(page).locator("[data-review-row]").first().tap();
    await expect(sheet(page).locator("[data-sheet-title]")).toHaveText("Comment · main.tex");
    await page.waitForTimeout(600);
    await shot("thread-sheet");
    await page.keyboard.press("Escape");

    await tab(page, "review").tap();
    await expect(page.locator("[data-review-row]").first()).toBeVisible();
    await page.waitForTimeout(400);
    await shot("review");

    await tab(page, "more").tap();
    await expect(sheet(page)).toBeVisible();
    await page.waitForTimeout(400);
    await shot("more");
});

test("screenshots of Literature, the reader, Chat, Verify and Files", async ({ api, authedPage: page }) => {
    const shot = (name: string) => page.screenshot({ path: path.join(SHOTS_DIR!, `${name}.png`) });
    const { id } = await compiledProject(api, "Phone shots 2", { "main.tex": CLAIM_MAIN });
    const paper = await readySamplePaper(api, id);
    const { claim, key } = await apiClaimOnSample(api, id, paper.id);
    const chat = await (await api.post(`/api/projects/${id}/chats`, { data: { title: "Related work gaps", paper_ids: [paper.id] } })).json();
    const visit = async (url: string, name: string, wait = 2500) => {
        await page.goto(url);
        await page.waitForTimeout(wait);
        await shot(name);
    };
    await visit(`/p/${id}/related`, "literature");
    await visit(`/p/${id}/related/${paper.id}?item=${key}`, "reader", 4000);
    await page.locator("[data-reader-mode]").getByRole("radio", { name: "PDF" }).tap();
    await page.waitForTimeout(3000);
    await shot("reader-pdf");
    await visit(`/p/${id}/chat/${chat.id}`, "chat-empty", 1500);
    const composer = page.getByPlaceholder(/Ask about the papers/);
    await composer.fill("What does the paper propose?");
    await page.locator("[data-chat-send]").tap();
    await page.locator("[data-dock-source]").first().waitFor({ timeout: 60_000 });
    await page.waitForTimeout(1500);
    await shot("chat");
    await page.locator("[data-dock-source]").first().tap();
    await page.waitForTimeout(600);
    await shot("chat-citation");
    await visit(`/p/${id}/claims`, "verify");
    await page.locator(`[data-verify-row="${claim}"]`).tap();
    await page.waitForTimeout(2000);
    await shot("verify-claim");
    await page.locator("[data-verify-tabs]").getByRole("radio", { name: "Evidence" }).tap();
    await page.waitForTimeout(3000);
    await shot("verify-evidence");
    await visit(`/p/${id}/files`, "files", 1500);
    await visit(`/p/${id}/files?path=main.tex`, "file", 1500);
    await visit(`/p/${id}/sources`, "sources", 1500);
    await visit(`/p/${id}/history`, "history", 1500);
    await visit(`/p/${id}/share`, "share", 1500);
});

test("screenshots of the project list, a row menu and the settings", async ({ api, authedPage: page }) => {
    const shot = (name: string) => page.screenshot({ path: path.join(SHOTS_DIR!, `${name}.png`) });
    const { id } = await compiledProject(api, "Phone shots 3");
    await apiComment(api, id, "main.tex", INTRO, "A comment for the list.");
    await page.goto("/");
    await expect(page.locator("[data-project]").first()).toBeVisible();
    await page.waitForTimeout(800);
    await shot("projects");
    await page.locator("[data-project]").first().locator("[data-row-main]").evaluate((el) => el.scrollIntoView());
    await page.locator("[data-testid=project-row-menu]").first().tap();
    await page.waitForTimeout(500);
    await shot("projects-row-menu");
    await page.goto("/?settings=appearance");
    await expect(sheet(page)).toBeVisible();
    await page.waitForTimeout(600);
    await shot("settings");
});
