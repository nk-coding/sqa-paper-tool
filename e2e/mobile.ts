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

/**
 * The on-screen keyboard as the phone shows it: the window loses a keyboard's height (Playwright has no
 * keyboard; keyboard.ts reads the height taken off the screen). `up = false` gives the height back.
 */
export async function onScreenKeyboard(page: Page, up: boolean): Promise<void> {
    await page.setViewportSize({ width: 390, height: up ? 500 : 844 });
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

/** What the phone guard (ADR 7 §5) finds wrong on the current screen: overflow and small targets. */
export interface FitProblems {
    overflow: string[];
    small: string[];
}

/**
 * Every visible element inside the viewport's width (or inside a box that scrolls or clips sideways),
 * and every control takes a finger: the 44 px disc centred on it answers a tap with the control itself
 * (`elementFromPoint` at its centre, rim and diagonals). That is the EFFECTIVE target, whatever
 * draws it: the control's own box or the transparent hit area around a compact control (index.css), and
 * it fails where a neighbour's target covers it or a clipping box cuts it off. Exempt as in the CSS rule:
 * switches and checkboxes (their 44 px label row counts), targets inside running text
 * (`data-inline-target`) and the PDF's text layer. A disabled control takes no tap; one the screen has
 * scrolled partly out of its scroller is checked once scrolled into view; the screen's edge counts as part
 * of a target that reaches it (the finger stops there).
 */
export async function phoneFit(page: Page): Promise<FitProblems> {
    return page.evaluate(() => {
        const vw = document.documentElement.clientWidth;
        const vh = document.documentElement.clientHeight;
        const name = (el: Element) => {
            const h = el as HTMLElement;
            const id = [...h.attributes].filter((a) => a.name.startsWith("data-") && !a.name.startsWith("data-v-")).map((a) => a.name).slice(0, 2).join(",");
            return `${el.tagName.toLowerCase()}${id ? `[${id}]` : ""} "${(h.getAttribute("aria-label") || h.textContent || "").trim().slice(0, 30)}"`;
        };
        const shown = (el: Element) => {
            const r = el.getBoundingClientRect();
            if (r.width < 2 || r.height < 2) return false;
            for (let p: Element | null = el; p; p = p.parentElement) {
                const s = getComputedStyle(p);
                if (s.visibility === "hidden" || s.display === "none" || Number(s.opacity) === 0 || p.closest("[aria-hidden=true],[inert]")) return false;
            }
            return true;
        };
        const sideways = (el: Element) => {
            for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
                const o = getComputedStyle(p).overflowX;
                if (o === "auto" || o === "scroll" || o === "hidden" || o === "clip") return true;
            }
            return false;
        };
        /** Wholly inside the viewport and inside every box around it that scrolls. */
        const inView = (el: Element) => {
            const r = el.getBoundingClientRect();
            if (r.top < 0 || r.left < 0 || r.bottom > vh || r.right > vw) return false;
            for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
                const s = getComputedStyle(p);
                if (![s.overflowX, s.overflowY].some((o) => o === "auto" || o === "scroll")) continue;
                const b = p.getBoundingClientRect();
                if (r.top < b.top - 0.5 || r.bottom > b.bottom + 0.5 || r.left < b.left - 0.5 || r.right > b.right + 0.5) return false;
            }
            return true;
        };
        /**
         * The points of the 44 px disc around the control's centre (a fingertip is round: the centre, four
         * points 21 px out along the axes, four 15 px out along the diagonals) that do not reach it.
         */
        const misses = (el: Element) => {
            const r = el.getBoundingClientRect();
            const cx = r.left + r.width / 2;
            const cy = r.top + r.height / 2;
            const out: string[] = [];
            const DISC = [[0, 0], [-21, 0], [21, 0], [0, -21], [0, 21], [-15, -15], [15, -15], [-15, 15], [15, 15]];
            for (const [dx, dy] of DISC) {
                // The screen's edge stops the finger: a target at the edge reaches past it.
                const x = Math.min(Math.max(cx + dx, 0.5), vw - 0.5);
                const y = Math.min(Math.max(cy + dy, 0.5), vh - 0.5);
                const hit = document.elementFromPoint(x, y);
                if (!hit || !el.contains(hit)) out.push(`${dx},${dy}→${hit ? name(hit).slice(0, 40) : "nothing"}`);
            }
            return out;
        };
        const overflow: string[] = [];
        if (document.documentElement.scrollWidth > vw + 1) overflow.push(`page ${document.documentElement.scrollWidth} > ${vw}`);
        for (const el of document.body.querySelectorAll("*")) {
            const r = el.getBoundingClientRect();
            if ((r.right > vw + 1 || r.left < -1) && shown(el) && !sideways(el)) overflow.push(name(el));
        }
        const CONTROLS = 'button, a[href], [role="button"], [role="tab"], [role="radio"], [role="menuitem"], [role="option"], input:not([type="hidden"]):not([type="file"]), textarea';
        const small: string[] = [];
        for (const el of document.body.querySelectorAll(CONTROLS)) {
            if (el.closest('[role="switch"], [role="checkbox"], [data-inline-target], .pdf-page') || el.matches(":disabled, [aria-disabled=true]")) continue;
            if (!shown(el) || !inView(el)) continue;
            const missed = misses(el);
            if (missed.length) small.push(`${name(el)}: ${missed.slice(0, 2).join("; ")}`);
        }
        return { overflow: [...new Set(overflow)].slice(0, 15), small: [...new Set(small)].slice(0, 15) };
    });
}
