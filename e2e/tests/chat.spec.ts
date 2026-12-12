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
