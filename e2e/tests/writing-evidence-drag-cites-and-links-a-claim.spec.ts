import type { Page } from "@playwright/test";
import {
    test, expect, uniq, apiProject, readySamplePaper, railItem, waitForEditor, editorText, expectDecoratedText, editorContent,
    expectEditorText,
} from "../fixtures";
import { WEB_URL } from "../ports";

test.describe.configure({ timeout: 300_000 });

const SENTENCE = "Attention replaces recurrence.";
const MAIN = [
    "\\documentclass{article}", "\\begin{document}", SENTENCE, "\\bibliographystyle{plain}", "\\bibliography{sqa-refs}",
    "\\end{document}", "",
].join("\n");
const SHOTS = process.env.E2E_SHOTS_DIR;

/** Opens the project's editor; a first load of the run may hit Vite re-optimizing deps: retry it. */
async function openEditor(page: Page, projectId: string): Promise<void> {
    for (let attempt = 1; ; attempt++) {
        await page.goto(`/p/${projectId}/files`);
        try {
            await expectEditorText(page, SENTENCE, 30_000);
            break;
        } catch (err) {
            if (attempt === 3) throw err;
        }
    }
    await waitForEditor(page, SENTENCE);
}

/** A tab of the reader's structure panel (the page may still be laying out the PDF beside it). */
async function openTab(page: Page, name: RegExp): Promise<void> {
    await page.getByRole("tab", { name }).click({ timeout: 30_000 });
}

/** Client point just left of the first `char` after `before` in the editor's rendered rows. */
async function pointBefore(page: Page, before: string, char: string): Promise<{ x: number; y: number }> {
    return editorContent(page).evaluate((el, [b, c]) => {
        for (const row of el.querySelectorAll<HTMLElement>(".view-line")) {
            const text = (row.textContent ?? "").replace(/ /g, " ");
            const at = text.indexOf(b);
            if (at < 0) continue;
            let want = text.indexOf(c, at + b.length);
            const walker = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
            for (let n = walker.nextNode(); n; n = walker.nextNode()) {
                const len = n.textContent?.length ?? 0;
                if (want < len) {
                    const range = document.createRange();
                    range.setStart(n, want);
                    range.setEnd(n, want + 1);
                    const r = range.getBoundingClientRect();
                    return { x: r.left + 1, y: r.top + r.height / 2 };
                }
                want -= len;
            }
        }
        throw new Error(`no row with ${b}`);
    }, [before, char] as const);
}

/** A real drag (Chromium DnD): from `source`, resting on the rail's Files item until the editor shows, onto `to()`. */
async function dragViaFiles(page: Page, source: ReturnType<Page["locator"]>, to: () => Promise<{ x: number; y: number }>, alt = false) {
    const box = (await source.boundingBox())!;
    await page.mouse.move(box.x + 20, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + 40, box.y + box.height / 2, { steps: 4 });
    const rail = (await railItem(page, "files").boundingBox())!;
    await page.mouse.move(rail.x + rail.width / 2, rail.y + rail.height / 2, { steps: 8 });
    await page.mouse.move(rail.x + rail.width / 2 + 1, rail.y + rail.height / 2, { steps: 2 });
    await expect(page).toHaveURL(/\/files/, { timeout: 5_000 });
    await expect.poll(() => editorText(page)).toContain("Attention replaces"); // laid out again
    const p = await to();
    await page.mouse.move(p.x, p.y, { steps: 10 });
    if (alt) await page.keyboard.down("Alt");
    await page.mouse.up();
    if (alt) await page.keyboard.up("Alt");
}

test("a figure dragged from the reader into the editor is cited and becomes a claim's evidence", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Drag cite"), { "main.tex": MAIN });
    const paper = await readySamplePaper(api, id);
    // Open the manuscript once (the editor stays mounted behind the reader), then the paper.
    await openEditor(page, id);
    await page.goto(`/p/${id}/related/${paper.id}`);
    await openTab(page, /Figures/);
    const figure = page.locator("li[data-item-key='fig:1']");
    await expect(figure).toHaveAttribute("draggable", "true");

    await dragViaFiles(page, figure, () => pointBefore(page, "recurrence", "."));

    await expect.poll(() => editorText(page)).toMatch(/recurrence~\\cite\{[^}]+\}\./);
    const key = /recurrence~\\cite\{([^}]+)\}/.exec(await editorText(page))![1];
    const quote = `Attention replaces recurrence~\\cite{${key}}.`;
    await expect.poll(async () => (await (await api.get(`/api/projects/${id}/claims`)).json()).length, { timeout: 15_000 }).toBe(1);
    const [claim] = await (await api.get(`/api/projects/${id}/claims`)).json();
    expect(claim).toMatchObject({ kind: "citation", cite_keys: [key], anchor: expect.objectContaining({ quote }) });
    // (The claim check may add evidence of its own later: only ours is asserted.)
    expect(claim.evidence.map((e: { item_key: string }) => e.item_key)).toContain("fig:1");
    await expectDecoratedText(page, "annot-claim", quote);
    await expect(page.getByText(/inserted, claim linked/)).toBeVisible();
    // The key was in sqa-refs.bib before the cite landed: a compile resolves it (no "[?]" in the PDF).
    const build = await (await api.post(`/api/projects/${id}/compile`, { data: {}, timeout: 150_000 })).json();
    expect(build.status).toBe("success");
    expect(JSON.stringify(build.diagnostics ?? [])).not.toMatch(/undefined/i);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/drop-cited-claim.png` });

    // A second item dropped right after the cite joins it and the claim (no nested \cite, no second claim).
    await page.goto(`/p/${id}/related/${paper.id}`);
    await openTab(page, /Tables/);
    const table = page.locator("li[data-item-key^='tab:']").first();
    const tableKey = await table.getAttribute("data-item-key");
    await dragViaFiles(page, table, () => pointBefore(page, `{${key}}`, ".")); // the line may wrap before the brace
    await expect.poll(async () => {
        const [c] = await (await api.get(`/api/projects/${id}/claims`)).json();
        return c.evidence.map((e: { item_key: string }) => e.item_key);
    }, { timeout: 15_000 }).toEqual(expect.arrayContaining(["fig:1", tableKey]));
    expect(await editorText(page)).toContain(`recurrence~\\cite{${key}}.`); // same paper: the key is there already
    expect((await (await api.get(`/api/projects/${id}/claims`)).json()).length).toBe(1);

    // Alt+drop: a quotation of the item with the cite; one undo takes the insertion back.
    const before = await editorText(page);
    await page.goto(`/p/${id}/related/${paper.id}`);
    await openTab(page, /Figures/);
    await dragViaFiles(page, page.locator("li[data-item-key='fig:2']"), () => pointBefore(page, "recurrence", "~"), true);
    await expect.poll(() => editorText(page)).toMatch(/recurrence ``[^']+''~\\cite\{/);
    // The quotation went inside the claimed sentence: the claim grows with it, it is not orphaned.
    await expect.poll(async () => {
        const [c] = await (await api.get(`/api/projects/${id}/claims`)).json();
        return [c.anchor.state, c.anchor.quote.includes("``")];
    }, { timeout: 15_000 }).toEqual(["ok", true]);
    await expect(page.getByText(/^Orphaned/)).toHaveCount(0);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/drop-quotation.png` });
    await editorContent(page).click();
    await page.keyboard.press("ControlOrMeta+z");
    await expect.poll(() => editorText(page)).toBe(before);
});

test("viewers get no draggable items and their editor refuses a dropped item", async ({ api, browser }) => {
    const { id } = await apiProject(api, uniq("Drag viewer"), { "main.tex": MAIN });
    const paper = await readySamplePaper(api, id);
    const name = uniq("viewer").toLowerCase();
    const user = await (await api.post("/api/users", { data: { username: name, password: "viewer-pass-1", role: "member" } })).json();
    const invitation = await (await api.post(`/api/projects/${id}/invitations`, { data: { user_id: user.id, role: "viewer" } })).json();

    const context = await browser.newContext({ locale: "en-US", viewport: { width: 1440, height: 900 } });
    await context.addInitScript(() => localStorage.setItem("sqa-papers-language", "en"));
    const page = await context.newPage();
    try {
        await page.goto("/login");
        await page.getByLabel("User name").fill(name);
        await page.getByLabel("Password").fill("viewer-pass-1");
        await page.getByRole("button", { name: "Sign in" }).click();
        await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
        // A cookie write from outside the page carries the app's Origin, as the browser's would (auth.md, "Origin check").
        const accept = await page.request.post(`/api/invitations/${invitation.id}/accept`, { headers: { Origin: WEB_URL } });
        expect(accept.ok()).toBeTruthy();
        await page.goto(`/p/${id}/related/${paper.id}`);
        await openTab(page, /Figures/);
        await expect(page.locator("li[data-item-key='fig:1']")).toBeVisible();
        await expect(page.locator("li[data-item-key='fig:1']")).not.toHaveAttribute("draggable", "true");

        await openEditor(page, id);
        const payload = { projectId: id, paperId: paper.id, paperRef: paper.ref, itemKey: "fig:1", text: "Figure 1", kind: "figure" };
        await page.locator("[data-testid='code-editor']:visible .monaco-editor").evaluate((el, data) => {
            const dt = new DataTransfer();
            dt.setData("application/x-sqa-evidence+json", JSON.stringify(data));
            const r = el.getBoundingClientRect();
            const at = { clientX: r.left + 200, clientY: r.top + 40, bubbles: true, cancelable: true, dataTransfer: dt };
            el.dispatchEvent(new DragEvent("dragover", at));
            el.dispatchEvent(new DragEvent("drop", at));
        }, payload);
        await page.waitForTimeout(1500);
        expect(await editorText(page)).not.toContain("\\cite");
        expect(await (await api.get(`/api/projects/${id}/claims`)).json()).toEqual([]);
    } finally {
        await context.close();
    }
});
