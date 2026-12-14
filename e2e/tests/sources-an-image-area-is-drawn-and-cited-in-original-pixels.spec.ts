import zlib from "node:zlib";
import { test, expect, uniq, apiProject, apiUploadSource, sourceAddress } from "../fixtures";

test.describe.configure({ timeout: 120_000 });

const MAIN = "\\documentclass{article}\n\\begin{document}\nThe plot.\n\\end{document}\n";
const W = 1600;
const H = 1000;

/** A W × H RGB PNG (four coloured quadrants), encoded here: no image files in the repo. */
function png(): Buffer {
    const raw = Buffer.alloc((W * 3 + 1) * H);
    for (let y = 0; y < H; y++) {
        const row = y * (W * 3 + 1);
        for (let x = 0; x < W; x++) {
            const at = row + 1 + x * 3;
            raw[at] = x < W / 2 ? 220 : 40;
            raw[at + 1] = y < H / 2 ? 200 : 60;
            raw[at + 2] = (x + y) % 255;
        }
    }
    const chunk = (type: string, data: Buffer) => {
        const len = Buffer.alloc(4);
        len.writeUInt32BE(data.length);
        const body = Buffer.concat([Buffer.from(type, "latin1"), data]);
        const crc = Buffer.alloc(4);
        crc.writeUInt32BE(zlib.crc32(body) >>> 0);
        return Buffer.concat([len, body, crc]);
    };
    const ihdr = Buffer.alloc(13);
    ihdr.writeUInt32BE(W, 0);
    ihdr.writeUInt32BE(H, 4);
    ihdr.set([8, 2, 0, 0, 0], 8); // 8 bit, RGB
    return Buffer.concat([
        Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
        chunk("IHDR", ihdr), chunk("IDAT", zlib.deflateSync(raw)), chunk("IEND", Buffer.alloc(0)),
    ]);
}

test("dragging over an image draws a visible rectangle and cites it as rect: in original pixels", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Sources image"), { "main.tex": MAIN });
    const { key } = await apiUploadSource(api, id, "plot.png", png());
    await page.goto(`/p/${id}/sources/${encodeURIComponent(key)}`);
    const viewer = page.locator("[data-source-viewer='image']");
    const preview = viewer.locator("[data-image-preview]");
    await expect(preview).toBeVisible({ timeout: 30_000 });
    await expect.poll(() => preview.evaluate((img: HTMLImageElement) => img.complete && img.naturalWidth)).toBe(W);
    await expect(viewer.locator("[data-image-size]")).toContainText(`${W}`);
    await expect(viewer.locator("[data-image-tool]").getByRole("radio", { name: "Select area" })).toHaveAttribute("aria-checked", "true");

    // The image is fitted (scaled down): drag from pixel (400, 250) to (1000, 700) of the original.
    const box = (await preview.boundingBox())!;
    const scale = box.width / W;
    expect(scale).toBeLessThan(1);
    const at = (x: number, y: number) => ({ x: box.x + x * scale, y: box.y + y * scale });
    const from = at(400, 250);
    const to = at(1000, 700);
    await page.mouse.move(from.x, from.y);
    await page.mouse.down();
    await page.mouse.move(to.x, to.y, { steps: 10 });
    await expect(viewer.locator("[data-image-draft]")).toBeVisible(); // the dashed rectangle while drawing
    await page.mouse.up();

    await expect(sourceAddress(page)).toHaveText(new RegExp(`^src:${key}@[0-9a-f]{12}#rect:\\d+,\\d+,\\d+,\\d+$`));
    const rect = /#rect:(\d+),(\d+),(\d+),(\d+)$/.exec((await sourceAddress(page).textContent())!)!.slice(1).map(Number);
    const slack = Math.ceil(1 / scale) + 1; // one screen pixel, widened to whole image pixels
    for (const [got, want] of rect.map((v, i) => [v, [400, 250, 1000, 700][i]])) expect(Math.abs(got - want)).toBeLessThanOrEqual(slack);

    // The selection is drawn: a solid 2 px border over the area dragged (the mark styles are loaded).
    const mark = viewer.locator("[data-image-mark='cited']");
    await expect(mark).toBeVisible();
    await expect(mark).toHaveClass(/src-rect/);
    const look = await mark.evaluate((el) => {
        const s = getComputedStyle(el);
        return { width: s.borderTopWidth, style: s.borderTopStyle, color: s.borderTopColor, left: s.borderLeftStyle };
    });
    expect(look).toMatchObject({ width: "2px", style: "solid", left: "solid" });
    expect(look.color).not.toMatch(/rgba\(0, 0, 0, 0\)|transparent/);
    const drawn = (await mark.boundingBox())!;
    expect(Math.abs(drawn.x - from.x)).toBeLessThanOrEqual(3);
    expect(Math.abs(drawn.x + drawn.width - to.x)).toBeLessThanOrEqual(3);
    expect(Math.abs(drawn.y + drawn.height - to.y)).toBeLessThanOrEqual(3);

    // At original pixels (zoom 100 %) the same rectangle is as wide as it is in the selector.
    await viewer.locator("[data-image-zoom]").click();
    await expect(viewer.locator("[data-image-zoom]")).toHaveText("100 %");
    await expect(sourceAddress(page)).toHaveText(new RegExp(`#rect:${rect.join(",")}$`));
    await expect.poll(async () => Math.round((await mark.boundingBox())!.width)).toBe(rect[2] - rect[0]);

    // The server reads the same rectangle (whole pixels, top-left origin) and serves its pixels.
    const content = await (await api.get(`/api/projects/${id}/sources/${encodeURIComponent(key)}/content`, { params: { selector: `rect:${rect.join(",")}` } })).json();
    expect(content.locator).toMatchObject({ kind: "rect", rects: [rect], unit: "px", image: { width: W, height: H } });
    const region = await api.get(`/api/projects/${id}/sources/${encodeURIComponent(key)}/image`, { params: { selector: `rect:${rect.join(",")}` } });
    expect(region.headers()["content-type"]).toBe("image/png");
    const pngWidth = (await region.body()).readUInt32BE(16);
    expect(pngWidth).toBe(rect[2] - rect[0]);
});
