import { test, expect, uniq, apiRelatedProject, railItem } from "../fixtures";
import { API_URL } from "../ports";

test("a project token shows its secret once, authenticates the agent API and sees only its project", async ({
    api,
    authedPage: page,
    playwright,
}) => {
    const { id } = await apiRelatedProject(api, uniq("Tokens"));
    const other = await apiRelatedProject(api, uniq("Elsewhere"));
    const name = uniq("pi");
    await page.goto(`/p/${id}/related`);
    // The project settings are a dialog over the project, addressed by ?projectSettings=<section>.
    await railItem(page, "settings").click();
    await expect(page).toHaveURL(/projectSettings=general/);
    const dialog = page.getByTestId("project-settings-dialog");
    await dialog.getByRole("tab", { name: "Agent tokens" }).click();
    await expect(page).toHaveURL(/projectSettings=tokens/);
    // Inline form: name first, then "New token" submits it.
    await dialog.getByLabel("Name", { exact: true }).fill(name);
    await dialog.getByRole("button", { name: "New token" }).click();

    await expect(dialog.getByText("Copy the secret now")).toBeVisible();
    // One button next to the secret copies everything the agent needs (addresses, token, scopes,
    // snippets). The new token's row has its own icon button, which copies the same text with a
    // placeholder instead of the secret (docs/agents/connect.md).
    const secretBox = dialog.getByTestId("token-secret");
    await expect(secretBox.getByRole("button", { name: "Copy setup for agent", exact: true })).toBeVisible();
    await expect(dialog.locator("li", { hasText: name }).getByTestId("copy-agent-setup")).toBeVisible();
    // The secret is url-safe base64 (may contain "-" and "_"): read the whole <code> element.
    const secret = (await page.locator("code", { hasText: "sqa_pat_" }).first().textContent())?.trim();
    expect(secret).toBeTruthy();

    const agent = await playwright.request.newContext({ baseURL: API_URL });
    const auth = { Authorization: `Bearer ${secret}` };
    const ping = await agent.get("/api/v1/agent/ping", { headers: auth });
    expect(ping.ok()).toBeTruthy();
    expect((await ping.json()).project_id).toBe(id);
    // The form starts at the "Read and edit" preset: everything but git.
    expect((await ping.json()).scopes).toEqual(["read", "register", "verify", "projects:read", "projects:write"]);
    expect((await agent.get(`/api/projects/${other.id}/papers`, { headers: auth })).ok()).toBeFalsy();
    const bad = await agent.get("/api/v1/agent/ping", { headers: { Authorization: "Bearer sqa_pat_nope_nope" } });
    expect(bad.status()).toBe(401);
    await agent.dispose();

    // After a reload the dialog is still open at the tokens, the secret gone for good.
    await page.reload();
    await expect(dialog.getByText(name)).toBeVisible();
    await expect(page.getByText(secret!)).toHaveCount(0);

    // The global settings (old address /settings/tokens) list the token read-only; its project link
    // opens the project with its settings at the tokens.
    await page.goto("/settings/tokens");
    const settings = page.getByTestId("settings-dialog");
    await expect(page).toHaveURL(/\/\?settings=tokens$/);
    await expect(settings.getByText(name)).toBeVisible();
    await expect(settings.getByRole("button", { name: "New token" })).toHaveCount(0);
    await settings.locator("li", { hasText: name }).getByRole("link").click();
    await expect(page).toHaveURL(new RegExp(`/p/${id}/related\\?projectSettings=tokens$`));
    await expect(dialog.getByText(name)).toBeVisible();
    await expect(settings).toHaveCount(0);
});
