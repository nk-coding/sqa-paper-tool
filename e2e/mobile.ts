import { expect, type APIRequestContext, type Page } from "@playwright/test";
import { apiProject, uniq } from "./fixtures";

/**
 * Helpers of the phone specs (`tests/mobile-*.spec.ts`, the `phone` project: 390 × 844, touch; the
 * mobile shell of ADR 7).
 */

export const INTRO = "Quokkas are small marsupials that live on islands.";
export const SECOND = "Wombats produce cubic droppings and dig long burrows.";
export const MAIN = ["\\documentclass{article}", "\\begin{document}", INTRO, "", SECOND, "\\end{document}", ""].join("\n");

/** Compiles the project through the API and waits until its build has a PDF. */
export async function apiCompile(api: APIRequestContext, projectId: string): Promise<void> {
    const res = await api.post(`/api/projects/${projectId}/compile`, { data: {} });
    expect(res.ok(), `compile failed: ${res.status()} ${await res.text()}`).toBeTruthy();
    await expect.poll(async () => {
        const b = await (await api.get(`/api/projects/${projectId}/builds/latest`)).json();
        return b.status === "running" ? "running" : b.pdf_url ? "pdf" : b.status;
    }, { timeout: 180_000, intervals: [2000] }).toBe("pdf");
}

/** A project with `main.tex` (two sentences), compiled. */
export async function compiledProject(api: APIRequestContext, name: string, files: Record<string, string> = { "main.tex": MAIN }) {
    const { id } = await apiProject(api, uniq(name), files);
    const project = await (await api.get(`/api/projects/${id}`)).json();
    if (project.main_path !== "main.tex") await api.patch(`/api/projects/${id}`, { data: { main_path: "main.tex" } });
    await apiCompile(api, id);
    return { id, title: project.title as string };
}

/** A comment thread on the first occurrence of `text` in `path`. */
export async function apiComment(api: APIRequestContext, projectId: string, path: string, text: string, body: string): Promise<string> {
    const files: { id: string; path: string }[] = await (await api.get(`/api/projects/${projectId}/files`)).json();
    const file = files.find((f) => f.path === path)!;
    const raw = await (await api.get(`/api/projects/${projectId}/files/${file.id}/raw`)).text();
    const start = raw.indexOf(text);
    expect(start, `"${text}" not in ${path}`).toBeGreaterThanOrEqual(0);
    const res = await api.post(`/api/projects/${projectId}/threads`, { data: { file_id: file.id, start, end: start + text.length, body } });
    expect(res.ok(), `thread failed: ${res.status()} ${await res.text()}`).toBeTruthy();
    return (await res.json()).id;
}

/** The tab bar's tab (pdf, review, literature, chat, more). */
export function tab(page: Page, id: string) {
    return page.locator(`[data-mobile-tabs] [data-mobile-tab="${id}"]`);
}

/** The words `text` on a page of the PDF tab. */
export function pdfWords(page: Page, text: string) {
    return page.getByTestId("mobile-pdf").locator("[data-page] span", { hasText: text }).first();
}

/** Selects the text of the PDF's text-layer span containing `text`, as a long press and the handles would. */
export async function selectInPdf(page: Page, text: string): Promise<void> {
    const span = pdfWords(page, text);
    await expect(span).toBeVisible({ timeout: 30_000 });
    await span.evaluate((el) => {
        const range = document.createRange();
        range.selectNodeContents(el);
        const sel = window.getSelection()!;
        sel.removeAllRanges();
        sel.addRange(range);
    });
}

/** The open bottom sheet. */
export function sheet(page: Page) {
    return page.locator("[data-sheet][data-state='open']");
}

export const CLAIMED = "The Transformer relies entirely on attention to draw global dependencies.";
export const CLAIM_MAIN = ["\\documentclass{article}", "\\begin{document}", CLAIMED, "\\end{document}", ""].join("\n");

/**
 * A claim on `CLAIMED` in `main.tex` citing the first sentence the sample paper's search finds for
 * "attention"; returns the claim id and the cited item key.
 */
export async function apiClaimOnSample(api: APIRequestContext, projectId: string, paperId: string): Promise<{ claim: string; key: string }> {
    const files: { id: string; path: string }[] = await (await api.get(`/api/projects/${projectId}/files`)).json();
    const main = files.find((f) => f.path === "main.tex")!;
    const hits: { key: string }[] = (await (await api.get(`/api/projects/${projectId}/papers/${paperId}/search`, { params: { q: "attention" } })).json()).hits;
    const key = hits.find((h) => h.key.startsWith("s:"))!.key;
    const start = CLAIM_MAIN.indexOf(CLAIMED);
    const res = await api.post(`/api/projects/${projectId}/claims`, {
        data: { file_id: main.id, start, end: start + CLAIMED.length, evidence: [{ paper: paperId, item_key: key }] },
    });
    expect(res.ok(), `claim failed: ${res.status()} ${await res.text()}`).toBeTruthy();
    return { claim: (await res.json()).id, key };
}
