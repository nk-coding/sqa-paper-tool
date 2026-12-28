import { test, expect, uniq, apiProject, openProject } from "../fixtures";

/**
 * A scan is a PDF whose pages are nothing but images, in formats only pdf.js's WASM decoders read
 * (docs/develop/architecture.md, "PDF viewer"). Without them the pages stayed blank with no error on
 * screen (the owner's report, 2026-12-28), so this looks at the pixels.
 */

/** The same 64 × 64 image, left half black, right half white, as scanners write it. */
const SCANS = [
    { filter: "JBIG2Decode", bits: 1, extra: "", data: "AAAAADAAAQAAABMAAABAAAAAQAAAAAAAAAAAAAAAAAAAASYAAQAAADAAAABAAAAAQAAAAAAAAAAAAAEmoNX///////////////////////////////gAgAg=" },
    { filter: "CCITTFaxDecode", bits: 1, extra: "/DecodeParms << /K -1 /Columns 64 /Rows 64 >>", data: "JqDV///////////////////////////////4AIAI" },
    {
        filter: "JPXDecode", bits: 8, extra: "",
        data: "AAAADGpQICANCocKAAAAFGZ0eXBqcDIgAAAAAGpwMiAAAAAtanAyaAAAABZpaGRyAAAAQAAAAEAAAQcHAAAAAAAPY29scgEAAAAAABEAAADnanAyY/9P/1EAKQAAAAAAQAAAAEAAAAAAAAAAAAAAAEAAAABAAAAAAAAAAAAAAQcBAf9SAAwAAAABAAUEBAAB/1wAE0BASEhQSEhQSEhQSEhQSEhQ/2QAJQABQ3JlYXRlZCBieSBPcGVuSlBFRyB2ZXJzaW9uIDIuNS40/5AACgAAAAAAZgAB/5PfgDAJT2BQqFDH2goACBifeL/H2hIAFyrhOC5/ovtQz8BAIW4MZFcJwgQvBmpg1XP/f8/AZDXyP+N9y8rIsVsHHLxuvnHr2DYbArJBsNfH2gwAXvrFP5v8/9k=",
    },
];

/** One page per scan, the image over the whole page and no text. */
function scannedPdf(): Buffer {
    const objs = ["<< /Type /Catalog /Pages 2 0 R >>", ""];
    const kids: string[] = [];
    const draw = "400 0 0 400 0 0 cm /I Do";
    for (const { filter, bits, extra, data } of SCANS) {
        const bytes = Buffer.from(data, "base64").toString("latin1");
        objs.push(`<< /Type /XObject /Subtype /Image /Width 64 /Height 64 /ColorSpace /DeviceGray /BitsPerComponent ${bits} /Filter /${filter} ${extra} /Length ${bytes.length} >>\nstream\n${bytes}\nendstream`);
        objs.push(`<< /Length ${draw.length} >>\nstream\n${draw}\nendstream`);
        objs.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 400] /Resources << /XObject << /I ${objs.length - 1} 0 R >> >> /Contents ${objs.length} 0 R >>`);
        kids.push(`${objs.length} 0 R`);
    }
    objs[1] = `<< /Type /Pages /Kids [${kids.join(" ")}] /Count ${kids.length} >>`;
    let out = "%PDF-1.5\n";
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

test("a scanned PDF shows its pages, whichever format the scanner wrote", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Scan"), { "main.tex": "\\documentclass{article}\n\\begin{document}\nShort.\n\\end{document}\n" });
    const up = await api.post(`/api/projects/${id}/files/upload`, {
        multipart: { file: { name: "scan.pdf", mimeType: "application/pdf", buffer: scannedPdf() }, path: "scan.pdf" },
    });
    expect(up.ok(), `upload failed: ${up.status()}`).toBeTruthy();
    await openProject(page, id, "Short.");
    await page.locator("[data-path='scan.pdf']").first().click();
    for (const [i, { filter }] of SCANS.entries()) {
        const canvas = page.locator(`[data-page='${i + 1}'] canvas`).first();
        await canvas.scrollIntoViewIfNeeded();
        /** Opacity and brightness at a quarter and at three quarters of the page's width. */
        const halves = () => canvas.evaluate((el: HTMLCanvasElement) => [0.25, 0.75].map((x) => {
            const [r, , , a] = el.getContext("2d")!.getImageData(Math.floor(el.width * x), Math.floor(el.height / 2), 1, 1).data;
            return a === 255 ? (r! < 64 ? "black" : r! > 192 ? "white" : "grey") : "unpainted";
        }));
        await expect.poll(halves, { message: filter, timeout: 20_000 }).toEqual(["black", "white"]);
    }
});
