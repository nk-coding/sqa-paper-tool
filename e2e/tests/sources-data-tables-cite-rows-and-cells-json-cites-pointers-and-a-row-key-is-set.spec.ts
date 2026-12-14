import type { APIRequestContext } from "@playwright/test";
import { test, expect, uniq, apiProject, apiUploadSource, sourceAddress } from "../fixtures";

test.describe.configure({ timeout: 120_000 });

const MAIN = "\\documentclass{article}\n\\begin{document}\nResults.\n\\end{document}\n";
/** `run` identifies a row; `model` repeats, so it cannot be the row key. */
const CSV = [
    "run,model,precision,recall",
    ...Array.from({ length: 12 }, (_, i) => `r${String(i + 1).padStart(2, "0")},${i % 2 ? "bert" : "lstm"},0.${70 + i},0.${60 + i}`),
    "",
].join("\n");
const JSON_DOC = JSON.stringify({
    rq1: { precision: 0.87, runs: [{ seed: 1, f1: 0.81 }, { seed: 2, f1: 0.83 }] },
    meta: { split: "test", date: "2026-12-01" },
}, null, 2);

async function spanText(api: APIRequestContext, projectId: string, key: string, selector: string): Promise<string> {
    const res = await api.get(`/api/projects/${projectId}/sources/${encodeURIComponent(key)}/content`, { params: { selector } });
    expect(res.ok(), `content ${selector}: ${res.status()} ${await res.text()}`).toBeTruthy();
    return (await res.json()).text;
}

test("a CSV source cites a row range and a cell as the server reads them, and an editor sets its row key", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Sources csv"), { "main.tex": MAIN });
    const { key } = await apiUploadSource(api, id, "results.csv", CSV);
    await page.goto(`/p/${id}/sources/${encodeURIComponent(key)}`);
    const grid = page.locator("[data-source-viewer='table'] [data-table-grid]");
    await expect(grid).toBeVisible({ timeout: 30_000 });
    await expect(page.locator("[data-table-toolbar]")).toContainText("12 rows");

    // A row number selects the row; Shift+click extends it to a range.
    await grid.locator("[data-row-no='3'] [data-row-head]").click();
    await expect(sourceAddress(page)).toHaveText(new RegExp(`^src:${key}@[0-9a-f]{12}#row:3$`));
    await grid.locator("[data-row-no='5'] [data-row-head]").click({ modifiers: ["Shift"] });
    await expect(sourceAddress(page)).toHaveText(new RegExp(`#row:3-5$`));
    for (const n of [3, 4, 5]) await expect(grid.locator(`[data-row-no='${n}'] [data-row-head]`)).toHaveAttribute("aria-selected", "true");
    await expect(grid.locator("[data-row-no='6'] [data-row-head]")).toHaveAttribute("aria-selected", "false");
    const rows = await spanText(api, id, key, "row:3-5");
    expect(rows).toContain("r03");
    expect(rows).toContain("r05");
    expect(rows).not.toContain("r06");

    // A cell selects the cell, its column named by the header; the server reads the same value.
    await grid.locator("[data-cell='4:2']").click();
    await expect(sourceAddress(page)).toHaveText(new RegExp(`#cell:4:precision$`));
    await expect(grid.locator("[data-cell='4:2']")).toHaveAttribute("aria-selected", "true");
    await expect(page.locator("[data-table-cell-value]")).toContainText("0.73");
    expect(await spanText(api, id, key, "cell:4:precision")).toContain("0.73");

    // Row key: a repeating column is refused (the error stays in the popover); `run` identifies every row.
    await page.locator("[data-row-key]").click();
    const popover = page.locator("[data-row-key-popover]");
    await popover.locator("[data-row-key-col='model']").click();
    await popover.locator("[data-row-key-save]").click();
    await expect(popover.locator("[data-row-key-error]")).toBeVisible();
    await popover.locator("[data-row-key-col='model']").click();
    await popover.locator("[data-row-key-col='run']").click();
    await popover.locator("[data-row-key-save]").click();
    await expect(popover).toHaveCount(0);
    await expect(page.locator("[data-row-key]")).toHaveText("Row key: run");
    const detail = await (await api.get(`/api/projects/${id}/sources/${encodeURIComponent(key)}`)).json();
    expect(detail.settings.row_key).toEqual(["run"]);
});

test("a JSON source opens its tree down to a node and cites its pointer", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Sources json"), { "main.tex": MAIN });
    const { key } = await apiUploadSource(api, id, "metrics.json", JSON_DOC);
    await page.goto(`/p/${id}/sources/${encodeURIComponent(key)}`);
    const tree = page.locator("[data-source-viewer='json'] [data-json-tree]");
    await expect(tree.locator("[data-json-pointer='/rq1']")).toBeVisible({ timeout: 30_000 });
    await expect(tree.locator("[data-json-pointer='/rq1/runs']")).toHaveCount(0); // closed until opened

    // Open /rq1 and /rq1/runs with their toggles, the second run by keyboard (→ opens).
    await tree.locator("[data-json-pointer='/rq1'] [data-json-toggle]").click();
    await tree.locator("[data-json-pointer='/rq1/runs'] [data-json-toggle]").click();
    await tree.locator("[data-json-pointer='/rq1/runs/1']").focus();
    await page.keyboard.press("ArrowRight");
    await expect(tree.locator("[data-json-pointer='/rq1/runs/1']")).toHaveAttribute("aria-expanded", "true");
    await tree.locator("[data-json-pointer='/rq1/runs/1/f1']").click();
    await expect(sourceAddress(page)).toHaveText(new RegExp(`^src:${key}@[0-9a-f]{12}#key:/rq1/runs/1/f1$`));
    await expect(tree.locator("[data-json-pointer='/rq1/runs/1/f1']")).toHaveAttribute("aria-selected", "true");
    const detail = page.locator("[data-json-detail]");
    await expect(detail).toContainText("/rq1/runs/1/f1");
    await expect(detail.locator(".view-line", { hasText: "0.83" })).toBeVisible({ timeout: 30_000 });
    expect(await spanText(api, id, key, "key:/rq1/runs/1/f1")).toBe("0.83");

    // An object node cites its whole subtree; a link with the pointer opens the way to it.
    await tree.locator("[data-json-pointer='/meta']").click();
    await expect(sourceAddress(page)).toHaveText(new RegExp(`#key:/meta$`));
    expect(JSON.parse(await spanText(api, id, key, "key:/meta"))).toEqual({ split: "test", date: "2026-12-01" });
    await page.goto(`/p/${id}/sources/${encodeURIComponent(key)}?sel=${encodeURIComponent("key:/rq1/runs/0/seed")}`);
    await expect(tree.locator("[data-json-pointer='/rq1/runs/0/seed']")).toHaveAttribute("aria-selected", "true", { timeout: 30_000 });
});
