import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import type { Page } from "@playwright/test";
import { test, expect, uniq, projectFileText } from "../fixtures";

/** Screenshots for review when BIBSHOTS names a directory (not part of the assertions). */
async function shot(page: Page, name: string) {
    if (process.env.BIBSHOTS) await page.screenshot({ path: path.join(process.env.BIBSHOTS, `${name}.png`) });
}

/** A ZIP with stored (uncompressed) entries. */
function zip(files: Record<string, string>): Buffer {
    const locals: Buffer[] = [], central: Buffer[] = [];
    let offset = 0;
    for (const [name, text] of Object.entries(files)) {
        const data = Buffer.from(text), id = Buffer.from(name);
        const head = Buffer.alloc(26); // version … extra length, the part both headers share
        head.writeUInt16LE(20, 0);
        head.writeUInt32LE(zlib.crc32(data), 10);
        head.writeUInt32LE(data.length, 14);
        head.writeUInt32LE(data.length, 18);
        head.writeUInt16LE(id.length, 22);
        const at = Buffer.alloc(14);
        at.writeUInt32LE(offset, 10);
        const local = Buffer.concat([Buffer.from("PK\x03\x04"), head, id, data]);
        central.push(Buffer.concat([Buffer.from("PK\x01\x02\x14\x00", "latin1"), head, at, id]));
        locals.push(local);
        offset += local.length;
    }
    const dir = Buffer.concat(central), end = Buffer.alloc(18);
    end.writeUInt16LE(central.length, 4);
    end.writeUInt16LE(central.length, 6);
    end.writeUInt32LE(dir.length, 8);
    end.writeUInt32LE(offset, 12);
    return Buffer.concat([...locals, dir, Buffer.from("PK\x05\x06"), end]);
}

const PAPER = "\\documentclass{article}\n\\usepackage{fontspec}\n\\begin{document}\nHello \\cite{vaswani2017}.\n\\bibliography{refs}\n\\end{document}\n";
const LETTER = "\\documentclass{letter}\n\\begin{document}\nDear editor\n\\end{document}\n";
const BIB = "@article{vaswani2017,\n  title = {Attention Is All You Need},\n  author = {Vaswani, Ashish},\n  year = {2017},\n}\n";

test("a LaTeX ZIP dropped on the project list becomes a project whose references can move to Literature", async ({ api, authedPage: page }, testInfo) => {
    const title = uniq("Overleaf");
    const saved = testInfo.outputPath(`${title}.zip`);
    fs.writeFileSync(saved, zip({ "paper.tex": PAPER, "letter.tex": LETTER, "refs.bib": BIB, "-old.tex": "x" }));
    await page.goto("/");
    const data = await page.evaluateHandle(([b64, name]) => {
        const dt = new DataTransfer();
        dt.items.add(new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], name, { type: "application/zip" }));
        return dt;
    }, [fs.readFileSync(saved).toString("base64"), `${title}.zip`] as const);
    const target = page.locator("[data-projects-drop]");
    await target.dispatchEvent("dragenter", { dataTransfer: data });
    await target.dispatchEvent("drop", { dataTransfer: data });

    const report = page.locator("[data-latex-import-report]");
    await expect(report).toContainText(`Imported as “${title}”`, { timeout: 30_000 });
    await expect(report.locator("[data-latex-import-main]")).toContainText("paper.tex");
    await expect(report.locator("[data-latex-import-engine]")).toContainText("xelatex");
    await expect(report.locator("[data-latex-import-skipped]")).toContainText("-old.tex");
    await shot(page, "10-latex-import");

    await report.locator("[data-latex-import-move='refs.bib']").click();
    const move = page.locator("[data-move-bib]");
    await move.locator("[data-move-bib-add]").click();
    await shot(page, "11-latex-import-move");
    await move.locator("[data-move-bib-run]").click();
    await expect(move.locator("[data-move-bib-result]")).toContainText("1 paper is in Literature.");
    await page.keyboard.press("Escape");
    await expect(report).toContainText("in Literature");

    await page.locator("[data-import-open]").click();
    await expect(page).toHaveURL(/\/p\/[0-9a-f-]{36}/);
    const id = page.url().match(/\/p\/([0-9a-f-]{36})/)![1];
    expect(await projectFileText(api, id, "paper.tex")).toContain("\\bibliography{sqa-refs}");
    expect(await projectFileText(api, id, "sqa-refs.bib")).toContain("@article{vaswani2017,");
});
