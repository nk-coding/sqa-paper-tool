import { test, expect, uniq, apiProject, apiClaimOn, railItem, waitForEditor } from "../fixtures";

/**
 * The Claims area holds everything about claims (it took over Literature's Claims tab): the checker
 * status filter narrows the queue; "Citations without claim" lists the \cite sites no claim covers and
 * creates nothing until "Create claim", which makes the claim in one click and shows it; an editor
 * deletes a claim from the area. Share-link guests read the area, even with an editor link: no review,
 * edit or check actions.
 */
test.describe.configure({ timeout: 120_000 });

const CLAIMED = "Wombats dig long burrows \\cite{wombat2020}.";
const UNCLAIMED = "Quokkas smile at every camera \\cite{quokka2021}.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", CLAIMED, "", UNCLAIMED, "\\end{document}", ""].join("\n");

test("the Claims area lists citations without claim, makes and deletes claims, and guests read it", async ({ api, authedPage: page, browser }) => {
    const { id } = await apiProject(api, uniq("Claims area"), { "main.tex": MAIN });
    const claimed = await apiClaimOn(api, id, "main.tex", CLAIMED);
    const claimIds = async () => ((await (await api.get(`/api/projects/${id}/claims`)).json()) as { id: string }[]).map((c) => c.id);

    await page.goto(`/p/${id}/claims?filter=all`);
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", claimed, { timeout: 60_000 });

    // A checker status no claim has: the queue is empty and the status shows as a chip; removing the
    // chip brings the claim back. The review state is a select above the queue, not a top-bar tab.
    await expect(page.locator("[data-workbench-bar] [data-verify-filter-select]")).toHaveCount(0);
    await page.locator("[data-claims-status-filter]").click();
    await page.getByRole("option", { name: /^contradicted/ }).click();
    await expect(page.locator("[data-verify-current]")).toHaveCount(0);
    await page.locator("[data-claims-chip='checker']").click();
    await expect(page.locator("[data-claims-chips]")).toHaveCount(0);
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", claimed);

    // Citations without claim: listed only; one click makes the claim and the area shows it.
    await page.goto(`/p/${id}/claims?filter=citations`);
    const sites = page.locator("[data-claims-citations]");
    await expect(sites.locator("[data-claims-site]")).toHaveCount(1, { timeout: 30_000 });
    await expect(sites).toContainText("Quokkas smile");
    await expect(sites).not.toContainText("Wombats");
    expect(await claimIds()).toEqual([claimed]);
    await sites.locator("[data-claims-create]").click();
    await expect(page).toHaveURL(/filter=all/);
    await expect.poll(async () => (await claimIds()).length, { timeout: 15_000 }).toBe(2);
    const made = (await claimIds()).find((c) => c !== claimed)!;
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", made, { timeout: 15_000 });

    // Deleted from the area: the queue moves on.
    await page.locator("[data-verify-more]").click();
    await page.getByRole("menuitem", { name: "Delete claim" }).click();
    await expect.poll(claimIds, { timeout: 15_000 }).toEqual([claimed]);
    await expect(page.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", claimed);

    // A guest with an editor link reads the Claims area: the claim, no actions.
    const link = await api.post(`/api/projects/${id}/share-links`, { data: { role: "editor", label: uniq("guest") } });
    expect(link.ok(), `share link: ${link.status()} ${await link.text()}`).toBeTruthy();
    const { url } = await link.json();
    const context = await browser.newContext({ locale: "en-US", viewport: { width: 1440, height: 900 } });
    await context.addInitScript(() => localStorage.setItem("sqa-papers-language", "en"));
    const guest = await context.newPage();
    try {
        await guest.goto(url);
        await guest.getByPlaceholder("Your name").fill("Gina Guest");
        await guest.getByRole("button", { name: "Continue" }).click();
        await waitForEditor(guest, "Wombats");
        await railItem(guest, "verify").click();
        await expect(guest).toHaveURL(/\/claims/);
        await expect(guest.locator("[data-verify-current]")).toHaveAttribute("data-verify-id", claimed, { timeout: 30_000 });
        await expect(guest.locator("[data-claims-details]")).toBeVisible();
        for (const action of ["[data-verify-actions]", "[data-verify-more]", "[data-verify-check]", "[data-verify-evidence-remove]"]) {
            await expect(guest.locator(action)).toHaveCount(0);
        }
    } finally {
        await context.close();
    }
});
