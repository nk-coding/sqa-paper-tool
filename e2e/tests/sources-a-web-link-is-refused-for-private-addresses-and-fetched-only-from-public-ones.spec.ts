import dns from "node:dns/promises";
import net from "node:net";
import type { Page } from "@playwright/test";
import { test, expect, uniq, apiProject, sourceAddress } from "../fixtures";

test.describe.configure({ timeout: 120_000 });

const MAIN = "\\documentclass{article}\n\\begin{document}\nAs documented online.\n\\end{document}\n";
/** A public-looking name that resolves to loopback (public DNS and many hosts files say 127.0.0.1 / ::1). */
const LOCAL_NAME = "localtest.me";
/** The e2e backend has no internet guarantee: the real fetch runs only with E2E_INTERNET=1. */
const INTERNET = process.env.E2E_INTERNET === "1";

/** Add link from the Sources panel's add menu; the dialog stays open on an error. */
async function addLink(page: Page, url: string) {
    await page.locator("[data-sources-panel] [data-add-source]").click();
    await page.locator("[data-add-source-link]").click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("Add a web link");
    await dialog.locator("[data-source-field]").fill(url);
    await dialog.getByRole("button", { name: "Add link" }).click();
    return dialog;
}

/** Whether `name` resolves here, and only to loopback addresses (the worker resolves it the same way). */
async function resolvesToLoopback(name: string): Promise<boolean> {
    try {
        const found = await dns.lookup(name, { all: true });
        return found.length > 0 && found.every((a) => (net.isIPv6(a.address) ? a.address === "::1" : a.address.startsWith("127.")));
    } catch {
        return false;
    }
}

test("Add link refuses a private address at once and the worker refuses a public name that resolves locally", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Sources web"), { "main.tex": MAIN });
    await page.goto(`/p/${id}/sources`);
    await expect(page.locator("[data-sources-panel] [data-add-source]")).toBeVisible({ timeout: 30_000 });

    // A literal private address breaks the static rules: 422, the reason in the dialog, no source made.
    const dialog = await addLink(page, "http://10.1.2.3/");
    await expect(dialog.locator("[data-source-field-error]")).toContainText("10.1.2.3 is a private address");
    expect(await (await api.get(`/api/projects/${id}/sources`)).json()).toEqual([]);
    // So do a cluster-internal name and a port outside 80/443.
    await dialog.locator("[data-source-field]").fill("http://metrics.svc/");
    await dialog.getByRole("button", { name: "Add link" }).click();
    await expect(dialog.locator("[data-source-field-error]")).toContainText("cluster-internal name");
    await dialog.locator("[data-source-field]").fill("http://example.org:8080/");
    await dialog.getByRole("button", { name: "Add link" }).click();
    await expect(dialog.locator("[data-source-field-error]")).toContainText("port 8080 is not allowed");
    await dialog.getByRole("button", { name: "Cancel" }).click();
    expect(await (await api.get(`/api/projects/${id}/sources`)).json()).toEqual([]);

    // A name passes the static rules; the worker resolves it and refuses the loopback address.
    test.skip(!(await resolvesToLoopback(LOCAL_NAME)), `${LOCAL_NAME} does not resolve to loopback here`);
    await addLink(page, `http://${LOCAL_NAME}/`);
    await expect(page).toHaveURL(/\/sources\/[^/?]+/, { timeout: 15_000 });
    await expect(page.locator("[data-web-unfetched] [data-web-url]")).toContainText(LOCAL_NAME);
    await expect(page.locator("[data-web-fetch-error='refused']")).toBeVisible({ timeout: 60_000 });
    await expect(page.locator("[data-web-fetch-state='failed']")).toContainText("The address was refused");
    const [source] = await (await api.get(`/api/projects/${id}/sources`)).json();
    expect(source.fetch).toMatchObject({ state: "failed", code: "refused" });
    expect(source.fetch.error).toMatch(/loopback/);
    expect(source.head).toBeNull(); // nothing was fetched, so there is no version to cite
});

test("with internet (E2E_INTERNET=1) a public page is fetched once and a paragraph is cited as p:n", async ({ api, authedPage: page }) => {
    test.skip(!INTERNET, "set E2E_INTERNET=1 to fetch https://example.com");
    const { id } = await apiProject(api, uniq("Sources web live"), { "main.tex": MAIN });
    await page.goto(`/p/${id}/sources`);
    await addLink(page, "https://example.com/");
    await expect(page).toHaveURL(/\/sources\/[^/?]+/, { timeout: 15_000 });
    const key = decodeURIComponent(/\/sources\/([^/?]+)/.exec(page.url())![1]);
    const text = page.locator("[data-source-viewer='web'] [data-web-text]");
    await expect(text).toBeVisible({ timeout: 60_000 });
    await expect(page.locator("[data-web-fetched]")).toBeVisible();
    await expect(text).toContainText("documentation examples");

    // A click on a paragraph (not a heading) cites it; the passage is marked.
    const para = text.locator("p[data-block]").first();
    const n = await para.getAttribute("data-block");
    await para.click();
    await expect(sourceAddress(page)).toHaveText(new RegExp(`^src:${key}@[0-9a-f]{12}#p:${n}$`));
    await expect(para).toHaveAttribute("data-cited", "true");
    const span = await (await api.get(`/api/projects/${id}/sources/${encodeURIComponent(key)}/content`, { params: { selector: `p:${n}` } })).json();
    expect(span.text.replace(/\s+/g, " ").trim()).toBe((await para.innerText()).replace(/\s+/g, " ").trim());
});
