import type { Page } from "@playwright/test";
import { test, expect, uniq, apiProject, openProject, readySamplePaper } from "../fixtures";

// Guard (docs/develop/architecture.md "Bars that fit"): between a small laptop and a wide screen every
// top bar and side panel header stays one line: nothing spills out of its bar, no two items overlap,
// items fold into compact forms or "…" instead.
test.describe.configure({ timeout: 300_000 });

const MAIN = "\\documentclass{article}\n\\begin{document}\nHello.\n\\end{document}\n";
// 768 px is the narrowest desktop shell; below it the mobile shell has bars of its own (ADR 7, guarded by
// mobile-every-screen-fits-the-phone-and-every-target-takes-a-finger.spec.ts).
const WIDTHS = [768, 900, 1100, 1400];
const BARS = "[data-workbench-bar], [data-fitting-bar], [data-panel-header]";

/** Problems of every bar on the page: spilled content, items outside the bar, overlapping items. */
async function barProblems(page: Page): Promise<string[]> {
    return page.locator(BARS).evaluateAll((bars, sel) => bars.flatMap((bar) => {
        const b = bar.getBoundingClientRect();
        if (!b.width || !(bar as HTMLElement).offsetParent) return [];
        const name = bar.getAttribute("data-testid") ?? bar.tagName.toLowerCase() + (bar.hasAttribute("data-panel-header") ? "[panel]" : "");
        const out: string[] = [];
        if (bar.scrollWidth > bar.clientWidth + 1) out.push(`${name}: content ${bar.scrollWidth} px in ${bar.clientWidth} px`);
        const items = [...bar.querySelectorAll<HTMLElement>("[data-bar-item], [data-bar-more]")]
            .filter((el) => el.parentElement?.closest(sel) === bar)
            .map((el) => ({ el, r: el.getBoundingClientRect() }))
            .filter(({ r }) => r.width > 0);
        for (const { el, r } of items) {
            const what = (el.textContent ?? "").trim().slice(0, 24) || el.innerHTML.slice(0, 40);
            if (r.left < b.left - 1 || r.right > b.right + 1) out.push(`${name}: "${what}" sticks out (${Math.round(r.left)}–${Math.round(r.right)} of ${Math.round(b.left)}–${Math.round(b.right)})`);
            if (r.top < b.top - 1 || r.bottom > b.bottom + 1) out.push(`${name}: "${what}" leaves the line`);
        }
        for (let i = 0; i < items.length; i++) {
            for (let j = i + 1; j < items.length; j++) {
                const [a, c] = [items[i], items[j]];
                if (a.el.contains(c.el) || c.el.contains(a.el)) continue;
                if (Math.min(a.r.right, c.r.right) - Math.max(a.r.left, c.r.left) > 1) out.push(`${name}: items overlap ("${a.el.textContent?.trim().slice(0, 16)}" / "${c.el.textContent?.trim().slice(0, 16)}")`);
            }
        }
        return out;
    }), BARS);
}

test("every top bar stays one line, inside its bar and without overlaps, from 768 px to 1400 px", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("A rather long project title that does not fit"), { "main.tex": MAIN });
    const paper = await readySamplePaper(api, id);
    await openProject(page, id, "Hello.");
    const routes = [`/p/${id}/files`, `/p/${id}/related/${paper.id}`, `/p/${id}/related`, `/p/${id}/sources`, `/p/${id}/claims`, `/p/${id}/chat`, "/"];
    const problems: string[] = [];
    for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: 800 });
        for (const url of routes) {
            await page.goto(url);
            await expect(page.locator(BARS).first()).toBeVisible();
            await page.waitForTimeout(600); // the bars settle within a few frames of the layout
            problems.push(...(await barProblems(page)).map((p) => `${width} px ${url.replace(id, "<p>")}: ${p}`));
        }
    }
    expect(problems).toEqual([]);
});
