import type { APIRequestContext, Page } from "@playwright/test";
import { test, expect, uniq, apiProject, settledBox, sourceAddress } from "../fixtures";

test.describe.configure({ timeout: 120_000 });

const MAIN = "\\documentclass{article}\n\\begin{document}\nThe threshold is 0.5.\n\\end{document}\n";
const SLOW = { timeout: 30_000 };

const noteLine = (page: Page, text: string) => page.locator("[data-source-view] [data-source-text] .view-line", { hasText: text });

async function head(api: APIRequestContext, projectId: string, key: string): Promise<{ version: string; seq: number }> {
    return (await (await api.get(`/api/projects/${projectId}/sources/${encodeURIComponent(key)}`)).json()).head;
}

/**
 * Drags over one rendered line of the note (a selection inside it). A click past the line's end first
 * drops any selection: pressing inside one would drag its text (the note is editable).
 */
async function selectIn(page: Page, text: string): Promise<void> {
    const box = await settledBox(noteLine(page, text));
    await page.mouse.click(box.x + box.width - 4, box.y + box.height / 2);
    await page.mouse.move(box.x + 8, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + 90, box.y + box.height / 2, { steps: 5 });
    await page.mouse.up();
}

test("a new note is written in its viewer, saved as versions, and a selection cites the paragraphs it touches", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Sources note"), { "main.tex": MAIN });
    await page.goto(`/p/${id}/sources`);
    const panel = page.locator("[data-sources-panel]");
    await panel.locator("[data-add-source]").click();
    await page.locator("[data-add-source-note]").click();
    const dialog = page.getByRole("dialog");
    await dialog.locator("[data-source-field]").fill("Threshold decision");
    await dialog.locator("[data-source-field]").press("Enter");
    await expect(dialog).toHaveCount(0);
    await expect(page).toHaveURL(/\/sources\/[^/?]+/, SLOW);
    const key = decodeURIComponent(/\/sources\/([^/?]+)/.exec(page.url())![1]);
    await expect(page.locator("[data-source-view] [data-source-name]")).toHaveText("Threshold decision");
    await expect(page.locator("[data-source-viewer='note']")).toBeVisible();

    // Type the note; it is saved two seconds after the last keystroke, as a new version.
    await page.locator("[data-source-view] [data-source-text] .view-lines").click();
    await page.keyboard.type("Decision log\n\nWe keep the threshold at 0.5.\nIt was agreed in the March meeting.\n\nThe seed stays 42.");
    await expect(page.locator("[data-note-state]")).toHaveText("Saved", SLOW);
    await expect.poll(async () => (await (await api.get(`/api/projects/${id}/sources/${key}/content`)).json()).text, SLOW)
        .toContain("It was agreed in the March meeting.");

    // Lines by default; Paragraphs cites every paragraph the selection touches. The note being written
    // is cited without a version: the head when the address is attached.
    await selectIn(page, "It was agreed");
    await expect(sourceAddress(page)).toHaveText(`src:${key}#L4`);
    await page.locator("[data-note-unit]").getByRole("radio", { name: "Paragraphs" }).click();
    await selectIn(page, "It was agreed");
    await expect(sourceAddress(page)).toHaveText(`src:${key}#p:2`);
    const span = await (await api.get(`/api/projects/${id}/sources/${key}/content`, { params: { selector: "p:2" } })).json();
    expect(span.text).toContain("We keep the threshold at 0.5.");
    expect(span.text).toContain("It was agreed in the March meeting.");
    expect(span.text).not.toContain("seed");

    // Typing and citing at once (well within the two seconds): the pending text is saved before the
    // selection is cited, so the head the address names already holds the new words.
    const before = await head(api, id, key);
    await noteLine(page, "The seed stays 42.").click();
    await page.keyboard.press("End");
    await page.keyboard.type(" Confirmed twice.");
    await expect(noteLine(page, "The seed stays 42. Confirmed twice.")).toBeVisible();
    await selectIn(page, "The seed stays");
    await expect(sourceAddress(page)).toHaveText(`src:${key}#p:3`);
    const now = await head(api, id, key);
    expect(now.seq).toBe(before.seq + 1);
    const seed = await (await api.get(`/api/projects/${id}/sources/${key}/content`, { params: { selector: "p:3" } })).json();
    expect(seed.text).toBe("The seed stays 42. Confirmed twice.");
    // Every save is a version: the version switch can open the older text.
    expect((await (await api.get(`/api/projects/${id}/sources/${key}`)).json()).versions.length).toBe(now.seq);
});
