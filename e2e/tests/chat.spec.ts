import { test, expect, readySamplePaper, uniq, apiRelatedProject, railItem } from "../fixtures";

test.describe.configure({ timeout: 300_000 });

test("a project chat answer from the mock model cites a source as a pill that opens the reader", async ({ api, authedPage: page }) => {
    const { id } = await apiRelatedProject(api, uniq("Chat"));
    const paper = await readySamplePaper(api, id);
    const created = await api.post(`/api/projects/${id}/chats`, { data: { title: uniq("chat"), paper_ids: [paper.id] } });
    expect(created.ok(), await created.text()).toBeTruthy();
    const chat = await created.json();

    await page.goto(`/p/${id}/chat/${chat.id}`);
    await expect(railItem(page, "chat")).toHaveAttribute("aria-current", "page");
    const composer = page.getByPlaceholder(/Ask about the papers/);
    await composer.fill("What does the paper propose?");
    await composer.press("Enter");

    const pill = page.locator("button.citation").first();
    await expect(pill).toBeVisible({ timeout: 60_000 });
    await pill.click();
    // Clicking a pill opens the cited paper in the reader column.
    await expect(page.locator("canvas").first()).toBeVisible({ timeout: 20_000 });
});

test("the chat section starts a chat from the first message typed into the composer shown right away", async ({ api, authedPage: page }) => {
    const { id } = await apiRelatedProject(api, uniq("Chat start"));

    await page.goto(`/p/${id}/chat`);
    const composer = page.getByPlaceholder(/Ask about the papers/);
    await expect(composer).toBeFocused();
    await expect(page.locator("[data-chat-scope]")).toContainText("All papers");
    await composer.fill("What is this project about?");
    await composer.press("Enter");

    await expect(page).toHaveURL(new RegExp(`/p/${id}/chat/[0-9a-f-]+$`));
    await expect(page.getByText("What is this project about?").first()).toBeVisible();
    // New chat goes back to the empty composer.
    await page.locator("[data-chat-new]").click();
    await expect(page).toHaveURL(new RegExp(`/p/${id}/chat$`));
    await expect(page.locator("[data-chat-start]")).toBeVisible();
});
