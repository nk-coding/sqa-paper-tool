import { test, expect, signIn } from "../fixtures";

test("a wrong password is refused and the right one opens the project list", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("User name").fill("e2e");
    await page.getByLabel("Password").fill("wrong");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText("User name or password is wrong.")).toBeVisible();

    await signIn(page);
    // The project list opens; outside a project the app rail has Projects and the settings gear only.
    await expect(page.getByRole("button", { name: "New project" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Settings" })).toBeVisible();
    await expect(page.getByRole("link", { name: /Library|Collections|Wanted/ })).toHaveCount(0);
});

test("an unauthenticated visit is sent to the sign-in page", async ({ page }) => {
    await page.goto("/settings");
    await expect(page).toHaveURL(/\/login/);
});

test("old library-era addresses lead to the project list", async ({ authedPage: page }) => {
    await page.goto("/collections");
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("button", { name: "New project" })).toBeVisible();
});
