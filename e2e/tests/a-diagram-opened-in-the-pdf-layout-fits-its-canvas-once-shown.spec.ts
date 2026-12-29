import { test, expect, uniq, apiProject, openProject } from "../fixtures";

/**
 * A HyLiMo diagram whose tab is restored while the source pane is hidden (the PDF layout) waits for
 * its canvas to have a size before fitting the picture: fitted into 0 × 0 it went to zoom 0.01 at
 * NaN, the browser logged "<pattern> attribute x: Expected length, NaN" on every render, and the
 * picture stayed off-centre once the pane showed.
 */
const MAIN = ["\\documentclass{article}", "\\begin{document}", "Diagrams.", "\\end{document}", ""].join("\n");
const DIAGRAM = [
    "// export: figures/flow.pdf", "classDiagram {", '    class("Paper") {', "        public {",
    "            title : string", "        }", "    }", "}", "",
].join("\n");

test("a diagram restored in the PDF layout fits its canvas once the pane shows", async ({ api, authedPage: page }) => {
    const { id } = await apiProject(api, uniq("Diagram"), { "main.tex": MAIN, "figures/flow.hyl": DIAGRAM });
    await openProject(page, id, "Diagrams.");
    await page.getByRole("treeitem", { name: "figures" }).click(); // folders start closed
    await page.getByText("flow.hyl", { exact: true }).click();
    const canvas = page.getByTestId("hylimo-canvas").locator(":scope:visible");
    await expect(canvas.getByText("Paper").first()).toBeVisible({ timeout: 30_000 });

    const layout = page.getByRole("radiogroup", { name: "Layout" });
    await layout.getByRole("radio", { name: "PDF", exact: true }).click();
    const nan: string[] = [];
    page.on("console", (m) => {
        if (m.text().includes("NaN")) nan.push(m.text());
    });
    await page.reload();
    await expect(layout.getByRole("radio", { name: "PDF", exact: true })).toHaveAttribute("aria-checked", "true");
    await page.waitForTimeout(3_000); // the hidden canvas would have fitted itself by now

    await layout.getByRole("radio", { name: "Both", exact: true }).click();
    await expect(canvas.getByText("Paper").first()).toBeVisible({ timeout: 30_000 });
    const transforms = await canvas.locator("svg g[transform]").evaluateAll((gs) => gs.map((g) => g.getAttribute("transform")!));
    expect(transforms.filter((t) => t.includes("NaN"))).toEqual([]);
    // The picture sits inside the canvas, not scrolled off it.
    const box = (await canvas.boundingBox())!;
    const paper = (await canvas.getByText("Paper").first().boundingBox())!;
    expect(paper.x).toBeGreaterThanOrEqual(box.x);
    expect(paper.x + paper.width).toBeLessThanOrEqual(box.x + box.width);
    expect(nan).toEqual([]);
});
