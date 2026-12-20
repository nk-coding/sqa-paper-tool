import fs from "node:fs";
import path from "node:path";
import { test, expect, uniq, apiProject, SAMPLE_PDF, waitForEditor, railItem, cursorLine } from "../fixtures";

// The machine may be loaded: cold Monaco, a fresh build of the frontend.
test.describe.configure({ timeout: 300_000 });

const FAR = 30;
const LAST = 60;
const MAIN = [
    "\\documentclass{article}",
    "\\begin{document}",
    ...Array.from({ length: FAR - 3 }, (_, i) => `Filler line ${i + 3}.`),
    "The wombat marker sits in the middle.",
    ...Array.from({ length: LAST - FAR - 1 }, (_, i) => `More filler ${i + FAR + 1}.`),
    "\\end{document}",
    "",
].join("\n");

test("Alt+Left walks back through an editor jump, Verify and a paper; Alt+Right goes forward again", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("NavHistory"), { "main.tex": MAIN });
    // A paper of the project (the reader opens it whatever its analysis state).
    const up = await api.post(`/api/projects/${id}/papers/upload`, {
        multipart: { file: { name: path.basename(SAMPLE_PDF), mimeType: "application/pdf", buffer: fs.readFileSync(SAMPLE_PDF) } },
    });
    expect(up.ok(), `upload failed: ${up.status()}`).toBeTruthy();
    const paperId: string = (await up.json()).id;
    // Both copies (side panel bar, main bar) show the one history; enabled state from the first.
    const back = page.getByTestId("nav-back").first();
    const forward = page.getByTestId("nav-forward").first();

    await page.goto(`/p/${id}/related/${paperId}`);
    await expect(page).toHaveURL(new RegExp(`/related/${paperId}`), { timeout: 60_000 });
    await expect(back).toBeDisabled({ timeout: 60_000 });

    await railItem(page, "verify").click();
    await expect(page).toHaveURL(/\/claims$/);
    await expect(back).toBeEnabled();

    await railItem(page, "files").click();
    await waitForEditor(page, "\\documentclass");
    // Where the file opened: its cursor (y-monaco's first sync leaves it at the end of the text).
    const opened = new RegExp(`^(1|${LAST + 1})$`);

    // A jump: a project search hit in the middle of the file.
    await page.keyboard.press("Control+Shift+F");
    await page.getByRole("textbox", { name: "Search in project" }).fill("wombat");
    await page.getByRole("tree").getByText("wombat", { exact: false }).last().click();
    await expect(cursorLine(page)).toHaveText(String(FAR), { timeout: 20_000 });

    await page.keyboard.press("Alt+ArrowLeft");
    await expect(cursorLine(page)).toHaveText(opened, { timeout: 20_000 });
    await page.keyboard.press("Alt+ArrowLeft");
    await expect(page).toHaveURL(/\/claims$/, { timeout: 20_000 });
    await page.keyboard.press("Alt+ArrowLeft");
    await expect(page).toHaveURL(new RegExp(`/related/${paperId}`), { timeout: 20_000 });
    await expect(back).toBeDisabled();

    await page.keyboard.press("Alt+ArrowRight");
    await expect(page).toHaveURL(/\/claims$/, { timeout: 20_000 });
    await page.getByTestId("project-main").getByTestId("nav-forward").click(); // Verify: the main bar's buttons
    await page.keyboard.press("Alt+ArrowRight");
    await expect(page).toHaveURL(/\/(files|search)$/, { timeout: 20_000 });
    await expect(cursorLine(page)).toHaveText(String(FAR), { timeout: 20_000 });
    await expect(forward).toBeDisabled();
});
