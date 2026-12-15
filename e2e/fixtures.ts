import path from "node:path";
import fs from "node:fs";
import { test as base, expect, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { API_URL, WEB_URL } from "./ports";

export const ADMIN = { username: "e2e", password: "e2e-pass" } as const;
export const SAMPLES_DIR = path.resolve(__dirname, "../samples");
/** The Transformer paper: figures, tables, equations, references (fetched by backend/scripts/fetch_samples.py). */
export const SAMPLE_PDF = path.join(SAMPLES_DIR, "arxiv-1706.03762.pdf");

/** A short unique suffix so parallel specs never collide on names. */
export function uniq(prefix: string): string {
    return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

/**
 * Signs in through the API and returns a request context carrying the session cookie. It sends the
 * app's Origin (PUBLIC_BASE_URL = WEB_URL), as a browser on the app does: cookie-authenticated
 * writes without it are refused (docs/develop/auth.md, "Origin check").
 */
export async function apiAs(playwright: { request: { newContext: Function } }): Promise<APIRequestContext> {
    const ctx: APIRequestContext = await playwright.request.newContext({ baseURL: API_URL, extraHTTPHeaders: { Origin: WEB_URL } });
    const res = await ctx.post("/api/auth/login", { data: ADMIN });
    expect(res.ok(), `login failed: ${res.status()}`).toBeTruthy();
    return ctx;
}

/**
 * Uploads the sample PDF into a project's related work (the shared store dedupes by hash, so only
 * the first upload of a run is analysed) and waits until the project paper is ready.
 */
export async function readySamplePaper(
    api: APIRequestContext, projectId: string, timeoutMs = 240_000,
): Promise<{ id: string; ref: string }> {
    if (!fs.existsSync(SAMPLE_PDF)) throw new Error(`missing ${SAMPLE_PDF}: run backend/scripts/fetch_samples.py`);
    const up = await api.post(`/api/projects/${projectId}/papers/upload`, {
        multipart: { file: { name: path.basename(SAMPLE_PDF), mimeType: "application/pdf", buffer: fs.readFileSync(SAMPLE_PDF) } },
    });
    expect(up.ok(), `upload failed: ${up.status()} ${await up.text()}`).toBeTruthy();
    const paper = await up.json();
    const deadline = Date.now() + timeoutMs;
    for (;;) {
        const p = await (await api.get(`/api/projects/${projectId}/papers/${paper.id}`)).json();
        if (p.state === "ready") return { id: p.id, ref: p.ref };
        if (p.state === "failed") throw new Error(`ingest failed: ${JSON.stringify(p)}`);
        if (Date.now() > deadline) throw new Error(`paper not ready after ${timeoutMs} ms (state ${p.state})`);
        await new Promise((r) => setTimeout(r, 2000));
    }
}

async function signIn(page: Page) {
    await page.goto("/login");
    await page.getByLabel("User name").fill(ADMIN.username);
    await page.getByLabel("Password").fill(ADMIN.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).not.toHaveURL(/\/login/);
}

type Fixtures = { api: APIRequestContext; authedPage: Page };

export const test = base.extend<Fixtures>({
    // English UI regardless of the default locale (de).
    page: async ({ page }, use) => {
        await page.addInitScript(() => localStorage.setItem("sqa-papers-language", "en"));
        await use(page);
    },
    api: async ({ playwright }, use) => {
        const ctx = await apiAs(playwright);
        await use(ctx);
        await ctx.dispose();
    },
    authedPage: async ({ page }, use) => {
        await signIn(page);
        await use(page);
    },
});

export { expect, signIn };

// ---- Projects --------------------------------------------------------------------------

/** A "related work only" project (no manuscript) made through the API. */
export async function apiRelatedProject(api: APIRequestContext, title: string): Promise<{ id: string }> {
    const res = await api.post("/api/projects", { data: { title, manuscript: false } });
    expect(res.ok(), `project create failed: ${res.status()} ${await res.text()}`).toBeTruthy();
    return { id: (await res.json()).id };
}

/** A project with a manuscript made through the API: the template's files plus the given text files. */
export async function apiProject(
    api: APIRequestContext, title: string, files: Record<string, string> = {}, template: "article" | "empty" = "empty",
): Promise<{ id: string }> {
    const res = await api.post("/api/projects", { data: { title, template } });
    expect(res.ok(), `project create failed: ${res.status()} ${await res.text()}`).toBeTruthy();
    const project = await res.json();
    for (const [path, content] of Object.entries(files)) {
        const f = await api.post(`/api/projects/${project.id}/files`, { data: { path, kind: "text", content } });
        expect(f.ok(), `file create failed: ${f.status()} ${await f.text()}`).toBeTruthy();
    }
    return { id: project.id };
}

/** The live text of a project file as the server has it. */
export async function projectFileText(api: APIRequestContext, projectId: string, path: string): Promise<string> {
    const files: { id: string; path: string }[] = await (await api.get(`/api/projects/${projectId}/files`)).json();
    const file = files.find((f) => f.path === path);
    if (!file) throw new Error(`no file ${path} in project ${projectId}`);
    const res = await api.get(`/api/projects/${projectId}/files/${file.id}/raw`);
    expect(res.ok(), `raw read failed: ${res.status()}`).toBeTruthy();
    return res.text();
}

/** The visible (active) editor tab: CodeEditor.vue's root (`data-readonly`) around Monaco. */
export function editorPane(page: Page) {
    return page.locator("[data-testid='code-editor']:visible");
}

/** The rendered text lines of the visible editor (Monaco renders only the lines in view). */
export function editorContent(page: Page) {
    return editorPane(page).locator(".monaco-editor .view-lines");
}

/**
 * The visible editor's rendered text in reading order. Monaco reuses its line elements, so their
 * DOM order is not the document's, and a wrapped line is several rows: sort rows by their top.
 * Rows are joined without separators (enough for "contains" checks within a line).
 */
export async function editorText(page: Page): Promise<string> {
    try {
        return await editorContent(page).evaluate((el) =>
            [...el.querySelectorAll<HTMLElement>(".view-line")]
                .sort((a, b) => parseFloat(a.style.top) - parseFloat(b.style.top))
                .map((row) => row.textContent ?? "")
                .join("")
                .replace(/\u00a0/g, " "), undefined, { timeout: 2_000 });
    } catch {
        return "";
    }
}

/** Waits until the visible editor shows `text` (rendered rows in reading order). */
export async function expectEditorText(page: Page, text: string | RegExp, timeout = 10_000): Promise<void> {
    const poll = expect.poll(() => editorText(page), { timeout });
    await (typeof text === "string" ? poll.toContain(text) : poll.toMatch(text));
}

/**
 * The text Monaco renders under an inline decoration class (`annot-comment`, `annot-claim`, …) in
 * reading order. One decoration may be split into several spans (one per token), so join them.
 */
export async function decoratedText(page: Page, className: string): Promise<string> {
    try {
        return await editorContent(page).evaluate((el, cls) =>
            [...el.querySelectorAll<HTMLElement>(".view-line")]
                .sort((a, b) => parseFloat(a.style.top) - parseFloat(b.style.top))
                .map((row) => [...row.querySelectorAll(`.${cls}`)].map((s) => s.textContent ?? "").join(""))
                .join("")
                .replace(/\u00a0/g, " "), className, { timeout: 2_000 });
    } catch {
        return "";
    }
}

/** Waits until the text under the decoration class `className` is exactly `text`. */
export async function expectDecoratedText(page: Page, className: string, text: string, timeout = 10_000): Promise<void> {
    await expect.poll(() => decoratedText(page, className), { timeout }).toBe(text);
}

/** The line number of the cursor in the visible editor (Monaco marks the active line number). */
export function cursorLine(page: Page) {
    return editorPane(page).locator(".margin-view-overlays .active-line-number");
}

/** Opens a project's files (editor) and waits until the active file is connected and shows `text`. */
export async function openProject(page: Page, projectId: string, text: string | RegExp): Promise<void> {
    await page.goto(`/p/${projectId}/files`);
    await waitForEditor(page, text);
}

/** Waits until the visible editor is live (connected) and shows `text`. */
export async function waitForEditor(page: Page, text: string | RegExp): Promise<void> {
    await expectEditorText(page, text, 20_000);
    await expect(page.getByText("Connecting …")).toHaveCount(0);
}

/** The project rail's item of a section (files, search, related, chat, history, share, settings). */
export function railItem(page: Page, section: string) {
    return page.getByTestId("project-rail").locator(`[data-section="${section}"]`);
}

/**
 * Puts the cursor at the end of the first editor line containing `text` (End per wrap point of a
 * wrapped line). A wrapped line is several rows, so a row is found by the text's start too.
 */
export async function cursorToLineEnd(page: Page, text: string): Promise<void> {
    const rows = editorContent(page).locator(".view-line");
    const whole = rows.filter({ hasText: text });
    await expect(rows.filter({ hasText: text.slice(0, 12) }).first()).toBeVisible();
    await ((await whole.count()) ? whole : rows.filter({ hasText: text.slice(0, 12) })).first().click();
    for (let i = 0; i < 3; i++) await page.keyboard.press("End");
}

// ---- Sources (ADR 2) -------------------------------------------------------------------

/** Uploads a file as a new source of the project (or, with `key`, a new version of that source). */
export async function apiUploadSource(
    api: APIRequestContext, projectId: string, name: string, content: string | Buffer, key?: string,
): Promise<{ key: string; id: string; head: { version: string; seq: number } }> {
    const buffer = typeof content === "string" ? Buffer.from(content, "utf-8") : content;
    const res = await api.post(`/api/projects/${projectId}/sources/upload`, {
        multipart: { file: { name, mimeType: "application/octet-stream", buffer }, ...(key ? { key } : {}) },
    });
    expect(res.ok(), `source upload failed: ${res.status()} ${await res.text()}`).toBeTruthy();
    return res.json();
}

/**
 * A claim on the first occurrence of `sentence` in a project text file, with optional evidence
 * (`paper` = a paper ref or a source address such as `src:eval-py#L3-L5`). Returns the claim's id.
 */
export async function apiClaimOn(
    api: APIRequestContext, projectId: string, path: string, sentence: string, evidence: { paper: string; item_key?: string }[] = [],
): Promise<string> {
    const files: { id: string; path: string }[] = await (await api.get(`/api/projects/${projectId}/files`)).json();
    const file = files.find((f) => f.path === path);
    if (!file) throw new Error(`no file ${path} in project ${projectId}`);
    const start = (await projectFileText(api, projectId, path)).indexOf(sentence);
    expect(start, `"${sentence}" not in ${path}`).toBeGreaterThanOrEqual(0);
    const res = await api.post(`/api/projects/${projectId}/claims`, {
        data: { file_id: file.id, start, end: start + sentence.length, evidence },
    });
    expect(res.ok(), `claim failed: ${res.status()} ${await res.text()}`).toBeTruthy();
    return (await res.json()).id;
}

/**
 * The bounding box of `locator` once it has one. Monaco re-renders its line elements while text
 * changes, so a box read right after typing may hit a detached element.
 */
export async function settledBox(locator: Locator): Promise<{ x: number; y: number; width: number; height: number }> {
    let box: Awaited<ReturnType<Locator["boundingBox"]>> = null;
    await expect.poll(async () => (box = await locator.boundingBox().catch(() => null)) !== null).toBe(true);
    return box!;
}

/** The address chip of the source view's selection bar (`src:<key>@<version>#<selector>`). */
export function sourceAddress(page: Page) {
    return page.locator("[data-source-view] [data-source-address]");
}
