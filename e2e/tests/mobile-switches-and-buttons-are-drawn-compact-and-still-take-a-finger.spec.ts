import { test, expect, readySamplePaper } from "../fixtures";
import { CLAIM_MAIN, apiClaimOnSample, apiComment, compiledProject, phoneFit } from "../mobile";
import type { Locator, Page } from "@playwright/test";

/**
 * Guard (ADR 7 §2, docs/develop/architecture.md "Mobile shell"): a phone draws its controls at their
 * compact desktop size — a segmented switch is a 28 px band, small buttons and the select 28–32 px, in
 * 44 px bands — while each still takes a finger over 44 × 44 px (the `.phone` hit area, index.css). The
 * owner found them drawn huge: "the top buttons in the claims are too large", the lone "open only"
 * button "is weird", and a line only saying "x papers" above the literature.
 */
test.describe.configure({ timeout: 300_000 });

const drawn = async (l: Locator) => (await l.boundingBox())!.height;

async function expectSlim(page: Page, band: Locator, controls: Locator[], what: string) {
    expect(await drawn(band), `${what}: band`).toBeLessThanOrEqual(48);
    for (const c of controls) expect(await drawn(c), `${what}: ${await c.textContent()}`).toBeLessThanOrEqual(32);
    expect((await phoneFit(page)).small, `${what}: tap targets`).toEqual([]);
}

test("the phone's switches, filters and claim buttons are drawn compact and keep 44 px targets", async ({ api, authedPage: page }) => {
    const { id } = await compiledProject(api, "Phone compact", { "main.tex": CLAIM_MAIN });
    const paper = await readySamplePaper(api, id);
    const { claim } = await apiClaimOnSample(api, id, paper.id);
    await apiComment(api, id, "main.tex", "Transformer relies", "Which Transformer exactly?");

    await page.goto(`/p/${id}/review`);
    const filter = page.locator("[data-review-filter]");
    const openOnly = page.locator("[data-review-open-only]");
    await expect(filter).toBeVisible();
    await expect(page.locator("[data-mobile-top-bar] [data-review-open-only]")).toHaveCount(0);
    const band = filter.locator("..");
    await expect(band.locator("[data-review-open-only]")).toBeVisible();
    await expectSlim(page, band, [filter, openOnly], "review");
    await expect(openOnly).toHaveAttribute("aria-label", "Open only");
    const pressed = await openOnly.getAttribute("aria-pressed");
    await openOnly.tap();
    await expect(openOnly).toHaveAttribute("aria-pressed", pressed === "true" ? "false" : "true");

    await page.goto(`/p/${id}/claims`);
    const select = page.locator("[data-verify-filter-select]");
    await expect(select).toBeVisible();
    await expectSlim(page, page.locator("[data-verify-progress]"), [select], "verify queue");
    await page.locator(`[data-verify-row="${claim}"]`).tap();
    const tabs = page.locator("[data-verify-tabs]");
    await expect(tabs).toBeVisible();
    await expectSlim(page, tabs.locator(".."), [tabs], "claim switch");
    const actions = page.locator("[data-verify-actions]");
    await expectSlim(page, actions, await actions.locator("button").all(), "claim actions");

    await page.goto(`/p/${id}/related`);
    await expect(page.locator("[data-related-sidebar] [data-row-main]")).toHaveCount(1);
    await expect(page.locator("[data-mobile-subtitle]")).toHaveText("1 paper");
    await expect(page.locator("[data-mobile-screen=related] [data-panel-header]")).toHaveCount(0);

    await page.goto(`/p/${id}/related/${paper.id}`);
    const bar = page.locator("[data-reader-bar]");
    await expect(bar).toBeVisible();
    await expectSlim(page, bar, [bar.locator("[data-reader-mode]"), bar.locator("[data-reader-ask]")], "reader bar");
});
