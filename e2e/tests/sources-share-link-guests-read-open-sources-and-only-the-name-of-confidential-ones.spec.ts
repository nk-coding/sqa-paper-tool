import type { APIRequestContext } from "@playwright/test";
import { test, expect, uniq, apiProject, apiUploadSource, apiClaimOn, railItem, waitForEditor } from "../fixtures";
import { API_URL } from "../ports";

test.describe.configure({ timeout: 120_000 });

const SENTENCE = "The evaluation script computes precision.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", SENTENCE, "\\end{document}", ""].join("\n");
const OPEN_CODE = "def precision(tp, fp):\n    return tp / (tp + fp)\n\nprint(precision(87, 13))\n";
const SECRET_CODE = "API_SECRET_MARKER = 'confidential-e2e-marker'\n";

test("share-link guests read open sources read-only and see only the name of a confidential one", async ({ api, browser, playwright }) => {
    const { id } = await apiProject(api, uniq("Sources guests"), { "main.tex": MAIN });
    const open = await apiUploadSource(api, id, "eval.py", OPEN_CODE);
    const secret = await apiUploadSource(api, id, "secret_eval.py", SECRET_CODE);
    const flag = await api.patch(`/api/projects/${id}/sources/${secret.key}`, { data: { confidential: true } });
    expect(flag.ok(), `confidential: ${flag.status()} ${await flag.text()}`).toBeTruthy();
    // One claim cites both: the guest sees both addresses (ADR 10), the content of the open one only.
    await apiClaimOn(api, id, "main.tex", SENTENCE, [{ paper: `src:${open.key}#L1-L2` }, { paper: `src:${secret.key}#L1` }]);
    const link = await api.post(`/api/projects/${id}/share-links`, { data: { role: "viewer", label: uniq("guest") } });
    expect(link.ok(), `share link: ${link.status()} ${await link.text()}`).toBeTruthy();
    const { url, token } = await link.json();

    // The API lists both; the confidential one's content routes answer 403.
    const guestApi: APIRequestContext = await playwright.request.newContext({ baseURL: API_URL, extraHTTPHeaders: { "X-Share-Token": token } });
    try {
        const listed: { key: string }[] = await (await guestApi.get(`/api/projects/${id}/sources`)).json();
        expect(listed.map((s) => s.key).sort()).toEqual([open.key, secret.key].sort());
        expect((await guestApi.get(`/api/projects/${id}/sources/${secret.key}`)).ok()).toBeTruthy();
        expect((await guestApi.get(`/api/projects/${id}/sources/${secret.key}/content`)).status()).toBe(403);
        expect((await guestApi.get(`/api/projects/${id}/sources/${secret.key}/versions/${secret.head.version}/raw`)).status()).toBe(403);
        expect((await guestApi.get(`/api/projects/${id}/sources/${open.key}/content`)).ok()).toBeTruthy();
        // …and cannot write to the open one.
        expect((await guestApi.patch(`/api/projects/${id}/sources/${open.key}`, { data: { confidential: true } })).ok()).toBeFalsy();
        expect((await guestApi.delete(`/api/projects/${id}/sources/${open.key}`)).ok()).toBeFalsy();
        const claims: { evidence: { source_key?: string }[] }[] = await (await guestApi.get(`/api/projects/${id}/claims`)).json();
        expect(claims.flatMap((c) => c.evidence.map((e) => e.source_key)).sort()).toEqual([open.key, secret.key].sort());
        expect(JSON.stringify(claims)).not.toContain("confidential-e2e-marker");
    } finally {
        await guestApi.dispose();
    }

    const context = await browser.newContext({ locale: "en-US", viewport: { width: 1440, height: 900 } });
    await context.addInitScript(() => localStorage.setItem("sqa-papers-language", "en"));
    const guest = await context.newPage();
    try {
        await guest.goto(url);
        await guest.getByPlaceholder("Your name").fill("Gina Guest");
        await guest.getByRole("button", { name: "Continue" }).click();
        await waitForEditor(guest, SENTENCE);

        // The rail has Sources; the panel lists both sources, without add menu or row actions.
        await railItem(guest, "sources").click();
        const panel = guest.locator("[data-sources-panel]");
        const row = panel.locator(`[data-source="${open.key}"]`);
        await expect(row).toContainText("eval.py");
        await expect(panel.locator("[data-source]")).toHaveCount(2);
        await expect(panel.locator(`[data-source="${secret.key}"]`)).toContainText("secret_eval.py");
        await expect(panel.locator("[data-add-source]")).toHaveCount(0);
        await row.hover();
        await expect(row.locator("[data-source-copy]")).toBeVisible();
        for (const action of ["new-version", "confidential", "remove"]) await expect(row.locator(`[data-source-${action}]`)).toHaveCount(0);

        // The source opens read-only: lines select and show their address, but there is nothing to link.
        await row.locator("[data-row-main]").click();
        const view = guest.locator("[data-source-view]");
        const line = view.locator(".view-line", { hasText: "return tp" });
        await expect(line).toBeVisible({ timeout: 30_000 });
        await line.click({ clickCount: 3 });
        await expect(view.locator("[data-source-address]")).toHaveText(new RegExp(`^src:${open.key}@[0-9a-f]{12}#L2$`));
        await expect(view.locator("[data-source-link-claim]")).toHaveCount(0);
        await expect(view.locator("[data-source-address]")).not.toHaveAttribute("draggable", "true");
        await guest.keyboard.type("x = 1");
        await expect(view.locator(".view-line", { hasText: "x = 1" })).toHaveCount(0);
        await expect(view.locator("[data-source-confidential-switch]")).toHaveCount(0);

        // The confidential source opens to its name and a note, never its content.
        await panel.locator(`[data-source="${secret.key}"] [data-row-main]`).click();
        await expect(view.locator("[data-source-withheld]")).toBeVisible({ timeout: 30_000 });
        await expect(view.locator("[data-source-name]")).toHaveText("secret_eval.py");
        await expect(guest.getByText("confidential-e2e-marker")).toHaveCount(0);
    } finally {
        await context.close();
    }
});
