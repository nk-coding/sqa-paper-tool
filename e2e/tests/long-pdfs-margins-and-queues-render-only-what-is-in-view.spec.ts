import type { APIRequestContext, Locator } from "@playwright/test";
import { test, expect, uniq, apiProject, openProject } from "../fixtures";

/**
 * Perf smoke (docs/develop/architecture.md, "Long PDFs and margins"; claim-verification.md, "Large queues"):
 * the DOM stays bounded however long the document or the queue, and the Review panel's rows stay
 * compact (a bounded number of elements per row; ADR 11). Bounds are counts, not
 * timings, so a loaded machine cannot make it flaky; they are generous (a regression to "render
 * everything" is ten times over them).
 */
test.describe.configure({ timeout: 420_000 });

const PAGES = 400;

/** A plain PDF with `n` text pages, built here (no fixture file): one font, one line per page. */
function pdfOf(n: number): Buffer {
    const objs: string[] = ["<< /Type /Catalog /Pages 2 0 R >>", "", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"];
    const kids: string[] = [];
    for (let p = 1; p <= n; p++) {
        const text = `BT /F1 18 Tf 72 760 Td (Page ${p} of the long document) Tj ET`;
        objs.push(`<< /Length ${text.length} >>\nstream\n${text}\nendstream`);
        objs.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents ${objs.length} 0 R >>`);
        kids.push(`${objs.length} 0 R`);
    }
    objs[1] = `<< /Type /Pages /Kids [${kids.join(" ")}] /Count ${n} >>`;
    let out = "%PDF-1.4\n";
    const offsets = objs.map((body, i) => {
        const at = out.length;
        out += `${i + 1} 0 obj\n${body}\nendobj\n`;
        return at;
    });
    const xref = out.length;
    out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("")}`;
    out += `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
    return Buffer.from(out, "latin1");
}

async function fileIds(api: APIRequestContext, id: string): Promise<Record<string, string>> {
    const files: { id: string; path: string }[] = await (await api.get(`/api/projects/${id}/files`)).json();
    return Object.fromEntries(files.map((f) => [f.path, f.id]));
}

/** `count` items (threads or claims) on the lines of `text`, one per line. */
async function annotateLines(api: APIRequestContext, id: string, fileId: string, text: string, kind: "threads" | "claims", count: number) {
    let at = 0;
    let made = 0;
    for (const line of text.split("\n")) {
        if (line.startsWith("Sentence") && made < count) {
            const body = kind === "threads" ? { body: `Note ${made}` } : { kind: "free" };
            const res = await api.post(`/api/projects/${id}/${kind}`, { data: { file_id: fileId, start: at, end: at + line.length, ...body } });
            expect(res.ok(), `${kind} failed: ${res.status()} ${await res.text()}`).toBeTruthy();
            made++;
        }
        at += line.length + 1;
    }
}

const mountedPages = (column: Locator) => column.locator(".pdf-page:not([data-page-placeholder])");

test("a 400-page PDF mounts only the pages near the view, from the first page to the last", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("LongPdf"), { "main.tex": "\\documentclass{article}\n\\begin{document}\nShort.\n\\end{document}\n" });
    const up = await api.post(`/api/projects/${id}/files/upload`, {
        multipart: { file: { name: "long.pdf", mimeType: "application/pdf", buffer: pdfOf(PAGES) }, path: "long.pdf" },
    });
    expect(up.ok(), `upload failed: ${up.status()}`).toBeTruthy();
    await openProject(page, id, "Short.");
    await page.locator("[data-path='long.pdf']").first().click();
    // The file's page column (the build's PDF pane beside it has its own pages).
    const column = page.locator(`[data-page='${PAGES}']`).locator("xpath=..");
    await expect(column.locator("[data-page]")).toHaveCount(PAGES, { timeout: 30_000 });
    await expect(column.locator("[data-page='1'] span", { hasText: "Page 1 of" }).first()).toBeAttached({ timeout: 30_000 });
    expect(await mountedPages(column).count()).toBeLessThanOrEqual(20);

    // To the end with the wheel, as a reader (the viewer re-aligns its opening jump to page 1 once,
    // unless the reader scrolled): the window moves along, the last page is rendered, still a handful mounted.
    const scroller = column.locator("xpath=..");
    await scroller.hover();
    await page.mouse.wheel(0, await scroller.evaluate((el) => el.scrollHeight));
    await expect(column.locator(`[data-page='${PAGES}'] span`, { hasText: `Page ${PAGES} of` }).first()).toBeAttached({ timeout: 30_000 });
    expect(await mountedPages(column).count()).toBeLessThanOrEqual(20);
    await expect(column.locator("[data-page='1'][data-page-placeholder]")).toHaveCount(1);
});

test("the Review panel renders only the cards near the view, one compact row per item with Document, and the queue the rows in view; the mark of a later page is scrolled to", async ({ api, authedPage: page }) => {
    // 120 sentences, ten per page: comments on all, claims on the first 80.
    const lines = Array.from({ length: 120 }, (_, n) => `Sentence ${n} says something about wombats.${n % 10 === 9 ? "\n\\clearpage" : "\n"}`);
    const body = lines.join("\n");
    const main = `\\documentclass{article}\n\\begin{document}\n${body}\n\\end{document}\n`;
    const { id } = await apiProject(api, uniq("LongMargin"), { "main.tex": main });
    const ids = await fileIds(api, id);
    await annotateLines(api, id, ids["main.tex"], main, "threads", 120);
    await annotateLines(api, id, ids["main.tex"], main, "claims", 80);

    await openProject(page, id, "Sentence 0 says");
    await page.getByTestId("project-rail").locator('[data-section="review"]').click();
    // This file: cards level with their lines, only those within a screen of the view in the DOM.
    const cards = page.locator("[data-review-panel] [data-margin-card]");
    await expect(cards.first()).toBeVisible({ timeout: 30_000 });
    expect(await cards.count()).toBeLessThan(60);
    // Document: rows.
    await page.locator("[data-review-scope]").getByRole("radio", { name: "Document" }).click();
    const reviewRows = page.locator("[data-review-panel] [data-review-item]");
    await expect(reviewRows).toHaveCount(120, { timeout: 30_000 }); // the comments (claims are filtered out by default)
    // Rows, not cards: a bounded number of elements per row, no card body but the open one.
    const listDom = await page.locator("[data-review-panel] [data-review-list]").evaluate((el) => el.getElementsByTagName("*").length);
    expect(listDom / 120).toBeLessThan(30);
    await expect(page.locator("[data-review-panel] [data-review-body]")).toHaveCount(0);

    await page.getByRole("button", { name: "Compile", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Compiled/ }).first()).toBeVisible({ timeout: 150_000 });

    await page.goto(`/p/${id}/claims`);
    const rows = page.locator("[data-verify-row]");
    await expect(rows.first()).toBeVisible({ timeout: 30_000 });
    expect(await rows.count()).toBeLessThan(60); // 80 claims

    // A claim on page 7: switching to the PDF brings its mark into view.
    const queue = page.locator("[data-verify-queue]");
    await queue.evaluate((el) => (el.scrollTop = el.scrollHeight * (65 / 80) - 100));
    await page.locator("[data-verify-row]", { hasText: "Sentence 65 says" }).first().click();
    await page.locator("[data-verify-view-switch]").getByRole("radio", { name: "PDF" }).click();
    const mark = page.locator("[data-verify-sentence-pdf] .pdf-mark:not(.pdf-mark-item)").first();
    await expect(mark).toBeAttached({ timeout: 30_000 });
    const viewer = page.locator("[data-verify-sentence-pdf] [data-page='1']").locator("xpath=../..");
    await expect.poll(async () => {
        const [m, v] = [await mark.boundingBox(), await viewer.boundingBox()];
        return !!m && !!v && m.y >= v.y && m.y + m.height <= v.y + v.height;
    }, { timeout: 15_000 }).toBe(true);
});
