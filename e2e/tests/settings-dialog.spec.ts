import { test, expect, uniq, apiRelatedProject, railItem } from "../fixtures";

test("the settings are a dialog over the current page and switch theme and language", async ({ authedPage: page }) => {
    await page.goto("/");
    const rail = page.getByTestId("app-rail");
    // No language or theme buttons in the rail any more: they live in the settings (Appearance).
    await expect(rail.getByRole("button", { name: /language|theme/i })).toHaveCount(0);
    await rail.getByRole("link", { name: "Settings" }).click();
    await expect(page).toHaveURL(/\/\?settings=account$/);
    const dialog = page.getByTestId("settings-dialog");
    await expect(dialog.getByText("Change password")).toBeVisible();

    await dialog.getByRole("tab", { name: "Appearance" }).click();
    await expect(page).toHaveURL(/settings=appearance/);
    await dialog.getByRole("button", { name: "Dark" }).click();
    await expect(page.locator("html")).toHaveClass(/dark/);
    await dialog.getByRole("button", { name: "Deutsch" }).click();
    await expect(dialog.getByRole("tab", { name: "Darstellung" })).toBeVisible();
    await dialog.getByRole("button", { name: "English" }).click();
    await dialog.getByRole("button", { name: "Light" }).click();
    await expect(page.locator("html")).not.toHaveClass(/dark/);

    // Escape closes it and leaves the page as it was.
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(page).toHaveURL(/\/$/);
});

test("the project settings are a dialog over the project and the old address opens it", async ({ api, authedPage: page }) => {
    const { id } = await apiRelatedProject(api, uniq("Settings"));
    await page.goto(`/p/${id}/settings`);
    // The first visit of the project shell on a fresh e2e server compiles it: allow for that.
    await expect(page).toHaveURL(new RegExp(`/p/${id}/related\\?projectSettings=general$`), { timeout: 30_000 });
    const dialog = page.getByTestId("project-settings-dialog");
    await expect(dialog.getByLabel("Project title")).toBeVisible();
    // The section behind it stays the related work; the gear is marked while the dialog is open.
    await expect(railItem(page, "settings")).toHaveAttribute("aria-current", "page");
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(page).toHaveURL(new RegExp(`/p/${id}/related$`));
});
