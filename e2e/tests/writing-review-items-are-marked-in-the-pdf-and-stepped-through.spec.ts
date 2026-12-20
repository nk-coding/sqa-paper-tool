import type { APIRequestContext, Locator, Page } from "@playwright/test";
import { test, expect, uniq, apiProject, openProject } from "../fixtures";

// Compiles through the dev compiler container (see start-backend.sh); the machine may be busy.
test.setTimeout(240_000);

const FIRST = "Quokkas are small marsupials that live on islands.";
const SECOND = "Wombats produce cubic droppings and dig long burrows.";
const OTHER = "Echidnas lay eggs although they are mammals of a kind.";
const MAIN = ["\\documentclass{article}", "\\begin{document}", `${FIRST} ${SECOND}`, "", OTHER, "\\end{document}", ""].join("\n");

const margin = (page: Page) => page.locator("[data-review-panel]");
/** The selected item's mark (the faint marks of every listed item are `.pdf-mark-item`). */
const marks = (page: Page) => page.getByTestId("pdf-pane").locator(".pdf-mark:not(.pdf-mark-item)");

async function mainFileId(api: APIRequestContext, projectId: string): Promise<string> {
    const files: { id: string; path: string }[] = await (await api.get(`/api/projects/${projectId}/files`)).json();
    return files.find((f) => f.path === "main.tex")!.id;
}

/** A comment thread (or a claim) on `text` of main.tex, through the API. */
async function annotate(api: APIRequestContext, projectId: string, fileId: string, text: string, kind: "threads" | "claims") {
    const start = MAIN.indexOf(text);
    const body = kind === "threads" ? { body: `About: ${text.slice(0, 12)}` } : { kind: "free" };
    const res = await api.post(`/api/projects/${projectId}/${kind}`, { data: { file_id: fileId, start, end: start + text.length, ...body } });
    expect(res.ok(), `${kind} create failed: ${res.status()} ${await res.text()}`).toBeTruthy();
}

async function compile(page: Page) {
    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 150_000 });
    await expect(page.locator("[data-page='1'] span", { hasText: "Wombats" }).first()).toBeVisible({ timeout: 30_000 });
}

/** Whether two boxes overlap. */
async function overlaps(a: Locator, b: Locator): Promise<boolean> {
    const [x, y] = [await a.boundingBox(), await b.boundingBox()];
    return !!x && !!y && x.x < y.x + y.width && y.x < x.x + x.width && x.y < y.y + y.height && y.y < x.y + x.height;
}

test("a selected review item is marked over its words in the PDF, and the Review panel steps through its items", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("PdfMark"), { "main.tex": MAIN });
    const fileId = await mainFileId(api, id);
    await annotate(api, id, fileId, SECOND, "threads");
    await annotate(api, id, fileId, OTHER, "threads");
    await openProject(page, id, "Wombats");
    await compile(page);
    await page.getByTestId("project-rail").locator('[data-section="review"]').click();
    await expect(margin(page)).toBeVisible();

    // One row per item; while the panel is open each item is marked faintly in the PDF, none selected.
    await expect(margin(page).locator("[data-review-item]")).toHaveCount(2);
    await expect(page.getByTestId("pdf-pane").locator(".pdf-mark-item").first()).toBeVisible({ timeout: 20_000 });
    await expect(marks(page)).toHaveCount(0);

    // Next: the first item in the text is selected and its sentence marked, starting mid-line after FIRST.
    await margin(page).locator("[data-margin-next]").click();
    await expect(margin(page).locator("[data-margin-position]")).toHaveText("1/2");
    await expect(marks(page).first()).toBeVisible({ timeout: 20_000 });
    const quokkas = page.locator("[data-page='1'] span", { hasText: "Quokkas" }).first();
    const lineStart = (await quokkas.boundingBox())!.x;
    const mark = (await marks(page).first().boundingBox())!;
    expect(mark.x).toBeGreaterThan(lineStart + 40); // follows the words, not the whole typeset line
    const echidnas = page.locator("[data-page='1'] span", { hasText: "Echidnas" }).first();
    expect(await overlaps(marks(page).first(), echidnas)).toBe(false);

    // Next again: the other paragraph; then it wraps around.
    await margin(page).locator("[data-margin-next]").click();
    await expect(margin(page).locator("[data-margin-position]")).toHaveText("2/2");
    await expect.poll(() => overlaps(marks(page).first(), echidnas), { timeout: 20_000 }).toBe(true);
    await margin(page).locator("[data-margin-next]").click();
    await expect(margin(page).locator("[data-margin-position]")).toHaveText("1/2");

    // The editor's keys do the same (Shift+Alt+F9 back, wrapping to the last item).
    await page.locator(".monaco-editor .view-lines").first().click();
    await page.keyboard.press("Shift+Alt+F9");
    await expect(margin(page).locator("[data-margin-position]")).toHaveText("2/2");

    // Folding the open row (a click on the empty list) clears the mark.
    await margin(page).locator("[data-review-item][data-expanded]").waitFor();
    const list = margin(page).locator("[data-review-list]");
    const box = await list.boundingBox();
    await list.click({ position: { x: box!.width / 2, y: box!.height - 8 } });
    await expect(margin(page).locator("[data-margin-position]")).toHaveText("–/2");
    await expect(marks(page)).toHaveCount(0);

    // Source-only: selecting marks nothing and does not bring the PDF back.
    const layout = page.getByRole("radiogroup", { name: "Layout" });
    await layout.getByRole("radio", { name: "Source", exact: true }).click();
    await margin(page).locator("[data-margin-next]").click();
    await expect(margin(page).locator("[data-margin-position]")).toHaveText("1/2");
    await expect(layout.getByRole("radio", { name: "Source", exact: true })).toHaveAttribute("aria-checked", "true");
    await expect(marks(page)).toHaveCount(0);
});

test("verify mode shows the claim's sentence in the compiled PDF and remembers the choice", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("VerifyPdf"), { "main.tex": MAIN });
    const fileId = await mainFileId(api, id);
    await annotate(api, id, fileId, SECOND, "claims");
    await annotate(api, id, fileId, OTHER, "claims");
    await openProject(page, id, "Wombats");
    await compile(page);

    await page.goto(`/p/${id}/claims`);
    const sentence = page.locator("[data-verify-sentence]");
    await expect(sentence).toHaveAttribute("data-verify-view", "source");
    await page.locator("[data-verify-view-switch]").getByRole("radio", { name: "PDF" }).click();
    const pdfMarks = page.locator("[data-verify-sentence-pdf] .pdf-mark:not(.pdf-mark-item)");
    await expect(pdfMarks.first()).toBeVisible({ timeout: 30_000 });
    const first = await page.locator("[data-verify-current]").getAttribute("data-verify-id");

    // Walking the queue moves the mark to the next sentence.
    const echidnas = page.locator("[data-verify-sentence-pdf] [data-page='1'] span", { hasText: "Echidnas" }).first();
    const wasOnEchidnas = await overlaps(pdfMarks.first(), echidnas);
    await page.keyboard.press("s");
    await expect(page.locator("[data-verify-current]")).not.toHaveAttribute("data-verify-id", first!);
    await expect.poll(() => overlaps(pdfMarks.first(), echidnas), { timeout: 20_000 }).toBe(!wasOnEchidnas);

    // Remembered: a reload opens the PDF view again.
    await page.reload();
    await expect(page.locator("[data-verify-sentence]")).toHaveAttribute("data-verify-view", "pdf", { timeout: 60_000 });
});
