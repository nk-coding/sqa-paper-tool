import { test, expect, readySamplePaper } from "../fixtures";
import { CLAIM_MAIN, apiClaimOnSample, apiComment, compiledProject, phoneFit, sheet, tab, type FitProblems } from "../mobile";

/**
 * Guard (ADR 7 §2, §5): every screen of the mobile shell fits a 390 px phone — nothing sticks out
 * sideways (only boxes that scroll sideways may hold wider content) — and every control takes a finger
 * over 44 × 44 px, measured as the EFFECTIVE target (what a tap there reaches, `phoneFit`), not the drawn
 * box: controls are drawn compact and the `.phone` hit area of index.css carries the target. Walks the project list, each tab, More and
 * its places, the sheets, the reader, the chat, Verify, the files and the settings.
 */
test.describe.configure({ timeout: 400_000 });

test("every phone screen fits the width and every control takes a finger", async ({ api, authedPage: page }) => {
    const { id } = await compiledProject(api, "Phone fit", { "main.tex": CLAIM_MAIN });
    const paper = await readySamplePaper(api, id);
    const { claim } = await apiClaimOnSample(api, id, paper.id);
    await apiComment(api, id, "main.tex", "Transformer relies", "Which Transformer exactly?");
    const chat = await (await api.post(`/api/projects/${id}/chats`, { data: { title: "Fit chat", paper_ids: [paper.id] } })).json();

    const problems: Record<string, FitProblems> = {};
    const check = async (screen: string) => {
        await page.waitForTimeout(800);
        const found = await phoneFit(page);
        if (found.overflow.length || found.small.length) problems[screen] = found;
    };
    const visit = async (url: string, screen: string, ready: string) => {
        await page.goto(url);
        await expect(page.locator(ready).first()).toBeVisible({ timeout: 30_000 });
        await check(screen);
    };

    await visit("/", "projects", "[data-mobile-projects-header]");
    await page.locator("[data-mobile-account]").tap();
    await expect(sheet(page)).toBeVisible();
    await check("account sheet");
    await visit(`/p/${id}`, "pdf", "[data-mobile-on-page]");
    await page.locator("[data-mobile-on-page]").tap();
    await check("page items sheet");
    await visit(`/p/${id}/review`, "review", "[data-review-row]");
    await page.locator("[data-review-row]").first().tap();
    await expect(sheet(page).locator("[data-review-item]")).toBeVisible();
    await check("thread sheet");
    await visit(`/p/${id}/related`, "literature", "[data-related-sidebar]");
    await visit(`/p/${id}/related/${paper.id}`, "reader", "[data-paper-text]");
    await visit(`/p/${id}/chat/${chat.id}`, "chat", "[data-mobile-chats]");
    await page.locator("[data-mobile-chats]").tap();
    await check("chats sheet");
    await visit(`/p/${id}/claims`, "verify", "[data-verify-queue]");
    await page.locator(`[data-verify-row="${claim}"]`).tap();
    await expect(page.locator("[data-verify-current]")).toBeVisible();
    await check("claim");
    await visit(`/p/${id}/files`, "files", "[data-mobile-files]");
    await visit(`/p/${id}/files?path=main.tex`, "file", "[data-file-text]");
    await visit(`/p/${id}/sources`, "sources", "[data-mobile-screen=sources]");
    await visit(`/p/${id}/history`, "history", "[data-mobile-screen=history]");
    await visit(`/p/${id}/share`, "share", "[data-mobile-screen=share]");
    await tab(page, "more").tap();
    await check("more sheet");
    await visit(`/p/${id}?projectSettings=general`, "project settings", "[data-sheet]");
    await visit("/?settings=account", "settings", "[data-sheet]");

    expect(problems).toEqual({});
});
